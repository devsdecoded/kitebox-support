"""Measure streaming and admission on a disposable loopback server."""

from __future__ import annotations

import argparse
import asyncio
import json
import socket
from collections.abc import AsyncIterator
from contextlib import aclosing
from importlib.metadata import version
from platform import python_version
from time import perf_counter_ns

import httpx
import uvicorn
from anyio import CancelScope
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import Response, StreamingResponse
from starlette.routing import Route
from starlette.types import Message, Receive, Scope, Send

EVENT_COUNT = 4
CADENCE_S = 0.040
CLEANUP_HOLD_S = 0.060
MEDIA_TYPE = "application/x-ndjson"


def elapsed_ms(origin: int, timestamp: int) -> float:
    return round((timestamp - origin) / 1_000_000, 3)


def event_line(number: int) -> bytes:
    return f'{{"number":{number}}}\n'.encode("ascii")


class Admission:
    def __init__(self) -> None:
        self.slot = asyncio.Semaphore(1)
        self.reservations: set[str] = set()
        self.queued = asyncio.Event()
        self.stream_cancelled = asyncio.Event()
        self.cleanup_allowed = asyncio.Event()
        self.origin = perf_counter_ns()
        self.timeline: list[dict] = []

    def mark(self, event: str, request: str) -> None:
        self.timeline.append(
            {"event": event, "request": request, "ms": elapsed_ms(self.origin, perf_counter_ns())}
        )

    async def stream(self, request: Request) -> Response:
        name = request.path_params["name"]
        if name not in ("first", "second", "third"):
            return Response(status_code=404)
        if name in self.reservations:
            return Response(status_code=409)
        if len(self.reservations) >= 2:
            self.mark("rejected", name)
            return Response("active slot and waiting place are full", status_code=503)
        if self.reservations:
            self.mark("queued", name)
            self.queued.set()
        self.reservations.add(name)
        return StreamingResponse(self.events(name), media_type=MEDIA_TYPE)

    async def events(self, name: str) -> AsyncIterator[bytes]:
        started = False
        try:
            async with self.slot:
                started = True
                self.mark("upstream_started", name)
                try:
                    yield event_line(1)
                    if name == "first":
                        await asyncio.Event().wait()
                except asyncio.CancelledError:
                    self.mark("stream_cancelled", name)
                    self.stream_cancelled.set()
                    with CancelScope(shield=True):
                        await self.cleanup_allowed.wait()
                    raise
                finally:
                    self.mark("upstream_stopped", name)
        finally:
            if started:
                self.mark("slot_released", name)
            self.reservations.remove(name)


async def measure_stream(client: httpx.AsyncClient, path: str, label: str, emitted: list[int]) -> dict:
    origin = perf_counter_ns()
    arrivals = []
    async with client.stream("GET", path) as response:
        response.raise_for_status()
        async for line in response.aiter_lines():
            arrivals.append((json.loads(line)["number"], perf_counter_ns()))
    events = [
        {"number": number, "emitted_ms": elapsed_ms(origin, sent), "arrived_ms": elapsed_ms(origin, arrival)}
        for sent, (number, arrival) in zip(emitted, arrivals, strict=True)
    ]
    return {"path": label, "status": response.status_code, "events": events}


async def measure_admission(client: httpx.AsyncClient, admission: Admission, cleanup_hold_s: float) -> dict:
    admission.origin = perf_counter_ns()
    async with asyncio.TaskGroup() as tasks:
        async with client.stream("GET", "/admission/first") as first, aclosing(first.aiter_lines()) as lines:
            first.raise_for_status()
            line = await anext(lines, None)
            if line is None or json.loads(line)["number"] != 1:
                raise RuntimeError("first stream closed before emitting event 1")
            second_task = tasks.create_task(client.get("/admission/second"))
            await admission.queued.wait()
            third = await client.get("/admission/third")
            admission.mark("client_close_requested", "first")

        await admission.stream_cancelled.wait()
        if not admission.slot.locked() or admission.reservations != {"first", "second"}:
            raise RuntimeError("slot or waiting reservation disappeared before upstream stop")
        admission.mark("cleanup_observed_pending", "first")
        await asyncio.sleep(cleanup_hold_s)
        admission.cleanup_allowed.set()

    second = second_task.result()
    if second.status_code != 200 or second.json() != {"number": 1}:
        raise RuntimeError("waiting request did not complete")
    return {
        "active_limit": 1,
        "waiting_limit": 1,
        "statuses": {"first": first.status_code, "second": second.status_code, "third": third.status_code},
        "remaining_reservations": len(admission.reservations),
        "timeline": admission.timeline,
    }


async def run_probe(cleanup_hold_s: float = CLEANUP_HOLD_S) -> dict:
    admission = Admission()
    emissions: dict[str, list[int]] = {"direct": [], "buffered": []}

    async def source(request: Request) -> Response:
        timestamps = emissions.get(request.path_params["mode"])
        if timestamps is None:
            return Response(status_code=404)

        async def events() -> AsyncIterator[bytes]:
            for number in range(1, EVENT_COUNT + 1):
                await asyncio.sleep(CADENCE_S)
                timestamps.append(perf_counter_ns())
                yield event_line(number)

        return StreamingResponse(events(), media_type=MEDIA_TYPE)

    async def buffering_proxy(_request: Request) -> Response:
        async with httpx.AsyncClient(base_url=base_url, trust_env=False) as upstream_client:
            async with upstream_client.stream("GET", "/source/buffered") as upstream:
                upstream.raise_for_status()
                chunks = [chunk async for chunk in upstream.aiter_bytes()]
        return Response(b"".join(chunks), media_type=MEDIA_TYPE)

    app = Starlette(
        routes=[
            Route("/source/{mode}", source),
            Route("/buffered", buffering_proxy),
            Route("/admission/{name}", admission.stream),
        ]
    )

    async def observed_app(scope: Scope, receive: Receive, send: Send) -> None:
        async def observed_receive() -> Message:
            message = await receive()
            if scope.get("path") == "/admission/first" and message["type"] == "http.disconnect":
                admission.mark("disconnect_observed", "first")
            return message

        await app(scope, observed_receive, send)

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        base_url = f"http://127.0.0.1:{listener.getsockname()[1]}"
        server = uvicorn.Server(
            uvicorn.Config(
                observed_app,
                http="h11",
                loop="asyncio",
                lifespan="off",
                ws="none",
                access_log=False,
                log_level="warning",
                timeout_graceful_shutdown=2,
            )
        )
        server_task = asyncio.create_task(server.serve(sockets=[listener]))
        try:
            async with asyncio.timeout(8):
                while not server.started:
                    if server_task.done():
                        server_task.result()
                        raise RuntimeError("loopback server exited before startup")
                    await asyncio.sleep(0.005)
                async with httpx.AsyncClient(base_url=base_url, trust_env=False) as client:
                    streaming = [
                        await measure_stream(client, "/source/direct", "direct", emissions["direct"]),
                        await measure_stream(
                            client, "/buffered", "simulated_buffering_proxy", emissions["buffered"]
                        ),
                    ]
                    admitted = await measure_admission(client, admission, cleanup_hold_s)
        finally:
            admission.cleanup_allowed.set()
            server.should_exit = True
            await asyncio.wait_for(server_task, timeout=4)

    return {
        "runtime": {
            "python": python_version(),
            **{name: version(name) for name in ("starlette", "uvicorn", "httpx", "h11", "anyio")},
        },
        "settings": {"source_cadence_ms": CADENCE_S * 1000, "stub_cleanup_hold_ms": cleanup_hold_s * 1000},
        "streaming": streaming,
        "admission": admitted,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cleanup-ms", type=int, default=round(CLEANUP_HOLD_S * 1000))
    args = parser.parse_args()
    if not 0 <= args.cleanup_ms <= 2000:
        parser.error("--cleanup-ms must be between 0 and 2000")
    print(json.dumps(asyncio.run(run_probe(args.cleanup_ms / 1000)), indent=2))
