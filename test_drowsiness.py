from detector import DrowsinessState, Throttle, eye_aspect_ratio
import server2

OPEN = [(0, 0), (1, 1), (2, 1), (3, 0), (2, -1), (1, -1)]


def test_eye_aspect_ratio():
    assert round(eye_aspect_ratio(OPEN), 3) == 0.667
    assert eye_aspect_ratio([(0, 0)] * 6) == 0.0


def test_calibration_then_escalation():
    state = DrowsinessState(calibration_frames=3)
    assert [state.update(0.3, t) for t in range(3)] == [None] * 3
    assert state.update(0.1, 10.0)["alert_level"] == "normal"
    assert state.update(0.1, 11.0)["alert_level"] == "warning"
    assert state.update(0.1, 12.0)["alert_level"] == "danger"
    assert state.update(0.3, 12.1)["status"] == "open"


def test_throttle_sends_changes_at_once():
    throttle = Throttle(interval=0.5)
    open_event = {"status": "open", "alert_level": "normal"}
    closed = {"status": "closed", "alert_level": "normal"}
    assert throttle.should_send(open_event, 0.0)
    assert not throttle.should_send(open_event, 0.1)
    assert throttle.should_send(closed, 0.2)
    assert throttle.should_send(closed, 0.8)


def test_server_uses_real_ear_counts_alerts_and_limits():
    server2.buckets.clear()
    client = server2.app.test_client()
    event = {"status": "closed", "duration": 1.2, "alert_level": "warning", "ear": 0.12}
    assert client.post("/eye", json=event).status_code == 200
    assert server2.latest_eye["ear_value"] == 0.12
    assert server2.eye_statistics["total_alerts"] == 1
    codes = [client.post("/eye", json=event).status_code for _ in range(30)]
    assert 429 in codes
    assert client.get("/").status_code == 200
