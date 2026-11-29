import json

from kalico_monitor.filament_events import FilamentEventTracker
from kalico_monitor.monitor import subscribe_request
from kalico_monitor.notifier import make_request
from kalico_monitor.storage import Outbox


def event(seq=1, boot="a" * 32):
    return {
        "schema": 1, "boot_id": boot, "seq": seq,
        "event_id": f"{boot}:{seq}", "kind": "jam_detected",
        "source": "hard", "force_g": 4200.0, "layer": 1,
        "window": {"samples": [[0, 10], [0.1, 4200]],
                   "duration_s": 0.1, "sample_count": 2},
    }


def test_journal_replay_is_deduplicated_across_restart(tmp_path):
    db = tmp_path / "alerts.db"
    state = {"generation": 2, "filename": "test.gcode"}
    e = event()
    status = {"filament_force": {"events": [e]}}
    store = Outbox(db, "printer")
    assert FilamentEventTracker(store).observe(status, state) == 1
    store.close()
    store = Outbox(db, "printer")
    try:
        tracker = FilamentEventTracker(store)
        assert tracker.observe(status, {"generation": 3}) == 0
        assert tracker.observe({"filament_force": {"events": [e, event(2)]}}, state) == 1
        assert tracker.observe({"filament_force": {"events": [event(1, "b" * 32)]}}, state) == 1
        rows = store.pending()
        assert len(rows) == 3
        alert = next(row for row in rows if json.loads(row["payload"]) == e)
        body, headers = make_request(alert, "secret", "printer", timestamp=1234)
        assert json.loads(body)["event"]["window"]["samples"] == e["window"]["samples"]
        assert "X-Webhook-Signature-V2" in headers
    finally:
        store.close()


def test_malformed_events_and_subscription(tmp_path):
    store = Outbox(tmp_path / "alerts.db", "printer")
    try:
        bad = event()
        bad["window"]["samples"] = [[0, float("nan")]]
        assert FilamentEventTracker(store).observe({"filament_force": {"events": [bad]}}, {}) == 0
        assert store.pending() == []
    finally:
        store.close()
    assert subscribe_request(True)["params"]["objects"]["filament_force"] == ["events"]
    assert "filament_force" not in subscribe_request(False)["params"]["objects"]
    assert "nozzle_force_monitor" not in subscribe_request(True)["params"]["objects"]


def test_sensor_fault_and_strict_schema(tmp_path):
    store = Outbox(tmp_path / "alerts.db", "printer")
    try:
        source = event()
        source["kind"] = "sensor_fault"
        source["sensor"] = "load_cell_probe"
        bad = {**event(2), "schema": True}
        tracker = FilamentEventTracker(store)
        assert tracker.observe({"filament_force": {"events": [source, bad]}}, {}) == 1
        row = store.pending()[0]
        assert row["kind"] == "filament_sensor_fault"
        assert row["severity"] == "critical"
        assert json.loads(row["payload"]) == source
    finally:
        store.close()


def test_source_incident_preserves_payload_and_delivery_order(tmp_path):
    store = Outbox(tmp_path / "alerts.db", "printer")
    try:
        first = {**event(), "incident_id": None}
        second = {**event(2), "kind": "jam_confirmed", "incident_id": first["event_id"]}
        assert FilamentEventTracker(store).observe({"filament_force": {"events": [first, second]}}, {}) == 2
        for row in store.unrouted():
            store.ensure_routes(row["id"], ("direct", "agent"))
        rows = store.pending_routes(route="direct")
        assert [row["kind"] for row in rows] == ["filament_jam_detected"]
        store.route_delivered(rows[0]["id"], "direct")
        assert json.loads(store.pending_routes(route="direct")[0]["payload"]) == second
        assert [row["kind"] for row in store.pending_routes(route="agent")] == ["filament_jam_detected"]
    finally:
        store.close()
