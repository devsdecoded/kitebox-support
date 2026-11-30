import asyncio

import pytest

from lessons.serving_streams.probe import run_probe


@pytest.fixture(scope="module")
def report():
    return asyncio.run(run_probe())


def test_buffering_preserves_events_but_holds_delivery(report):
    direct, buffered = report["streaming"]
    assert direct["path"] == "direct"
    assert buffered["path"] == "simulated_buffering_proxy"
    for sample in (direct, buffered):
        assert sample["status"] == 200
        assert [event["number"] for event in sample["events"]] == [1, 2, 3, 4]
        assert all(event["arrived_ms"] >= event["emitted_ms"] for event in sample["events"])
    assert direct["events"][0]["arrived_ms"] < direct["events"][-1]["emitted_ms"]
    assert buffered["events"][0]["arrived_ms"] >= buffered["events"][-1]["emitted_ms"]


def test_disconnect_does_not_release_the_slot_until_upstream_stops(report):
    marks = [(row["event"], row["request"]) for row in report["admission"]["timeline"]]
    ordered = [
        ("client_close_requested", "first"),
        ("disconnect_observed", "first"),
        ("stream_cancelled", "first"),
        ("cleanup_observed_pending", "first"),
        ("upstream_stopped", "first"),
        ("slot_released", "first"),
        ("upstream_started", "second"),
    ]
    assert [mark for mark in marks if mark in ordered] == ordered


def test_bounded_admission_rejects_third_request_before_upstream_work(report):
    admission = report["admission"]
    assert admission["statuses"] == {"first": 200, "second": 200, "third": 503}
    marks = [(row["event"], row["request"]) for row in admission["timeline"]]
    assert marks.index(("queued", "second")) < marks.index(("rejected", "third"))
    assert ("upstream_started", "third") not in marks
    assert admission["remaining_reservations"] == 0
