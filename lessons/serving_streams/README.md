# Streaming, disconnects and admission

Run from the course `repo/` with Python 3.12 or newer and the existing Uvicorn, Starlette, HTTPX, AnyIO and h11 packages. The probe starts an ephemeral `127.0.0.1` listener and shuts it down after the measurements. All work is CPU-only.

```sh
python -B -m lessons.serving_streams.probe
python -B -m pytest -q -p no:cacheprovider lessons/serving_streams
```

## What the client receives

The same async stub emits four numbered JSON lines with a target sleep of 40 ms between emissions. The direct request reads the stub over HTTP. The simulated proxy makes a second localhost HTTP request to that same stub and holds the entire response body before sending it to the client. Both paths use the same line parser. Emission and parsed arrival are timed on the same monotonic clock, relative to the start of each request.

In the [saved run](../../results/serving-streams/probe.json), both clients received `1, 2, 3, 4` with HTTP 200.

| Path | Delay from emission to arrival for event 1 | Time from first to last parsed arrival |
|---|---:|---:|
| Direct | 0.492 ms | 139.869 ms |
| Simulated whole-response buffering | 142.914 ms | 0.003 ms |

The stable comparison is the order of events. The direct client parses event 1 before event 4 is emitted. The buffered client parses event 1 only after event 4 is emitted. The sample timings vary with scheduling. The proxy is a deliberate simulation of whole-response buffering.

## When the waiting request can start

The application reserves one active upstream slot and one waiting place. The first request receives event 1 and remains active. The second waits. The third receives HTTP `503` before any upstream work starts. The client closes the first stream after the rejection. The server records an actual ASGI `http.disconnect`, then the stream coroutine records cancellation. The stub deliberately holds cleanup for a target 60 ms so the probe can check that the first reservation and the waiting request are still present. The upstream stop and slot release are stamped separately.

| Event | Saved run, ms from the start of the first request |
|---|---:|
| Client requests close | 6.529 |
| Server receives `http.disconnect` | 6.934 |
| Stream observes cancellation | 7.009 |
| Probe confirms cleanup is pending and the slot is still held | 7.062 |
| Stub confirms it stopped | 76.114 |
| Slot is released | 76.138 |
| Waiting request starts upstream | 76.171 |

The waiting request then completes with HTTP `200` and no reservations remain. The first request's HTTP `200` records the response start. Its trace records the subsequent disconnect. These measurements cover the loopback stub, the simulated proxy and application admission. They provide no measured Ollama, NGINX or GPU timing.

## Try a longer cleanup

Run `python -B -m lessons.serving_streams.probe --cleanup-ms 250`. Compare the elapsed time from `stream_cancelled` to `upstream_started` for the waiting request against the default run. Check that stop and release still happen before that start.
