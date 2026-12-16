"""Eye Aspect Ratio drowsiness detector (webcam or Raspberry Pi).

Rewritten in December 2026 after I lost access to the original Raspberry Pi script.
Needs dlib's shape_predictor_68_face_landmarks.dat next to this file.
Usage: python detector.py --server http://localhost:5000
"""
import argparse
import math
import queue
import statistics
import threading
import time

LEFT_EYE, RIGHT_EYE = range(36, 42), range(42, 48)  # 68-point landmark indices
CALIBRATION_FRAMES = 60
WARNING_SECONDS, DANGER_SECONDS = 1.0, 2.0
HEARTBEAT_SECONDS = 0.5


def eye_aspect_ratio(p):
    """EAR = (|p2-p6| + |p3-p5|) / (2 |p1-p4|) for six (x, y) eye points."""
    width = math.dist(p[0], p[3])
    if width == 0:
        return 0.0
    return (math.dist(p[1], p[5]) + math.dist(p[2], p[4])) / (2.0 * width)


class DrowsinessState:
    """Calibrates a per-driver threshold, then times continuous eye closure."""

    def __init__(self, ratio=0.75, calibration_frames=CALIBRATION_FRAMES):
        self.ratio = ratio
        self.calibration_frames = calibration_frames
        self.samples = []
        self.threshold = None
        self.closed_since = None

    def update(self, ear, now):
        if self.threshold is None:  # the driver looks ahead with eyes open
            self.samples.append(ear)
            if len(self.samples) >= self.calibration_frames:
                self.threshold = self.ratio * statistics.median(self.samples)
            return None
        if ear >= self.threshold:
            self.closed_since = None
            return {"status": "open", "duration": 0.0, "alert_level": "normal", "ear": ear}
        if self.closed_since is None:
            self.closed_since = now
        duration = now - self.closed_since
        level = ("danger" if duration >= DANGER_SECONDS
                 else "warning" if duration >= WARNING_SECONDS else "normal")
        return {"status": "closed", "duration": round(duration, 2), "alert_level": level, "ear": ear}

    def reset_closure(self):
        """Call when the face is lost, so the gap is not counted as closure."""
        self.closed_since = None


class Throttle:
    """Send state changes at once; otherwise at most one update per interval."""

    def __init__(self, interval=HEARTBEAT_SECONDS):
        self.interval = interval
        self.last_time = None
        self.last_key = None

    def should_send(self, event, now):
        key = (event["status"], event["alert_level"])
        if key == self.last_key and now - self.last_time < self.interval:
            return False
        self.last_key, self.last_time = key, now
        return True


def sender(url, outbox):
    """Posts in the background so a slow network never stalls the camera loop."""
    import requests

    session = requests.Session()
    while True:
        event = outbox.get()
        attempts = 3 if event["alert_level"] != "normal" else 1
        for attempt in range(attempts):
            try:
                if session.post(url, json=event, timeout=2).ok:
                    break
            except requests.RequestException as error:
                print(f"send failed: {error}")
            time.sleep(0.2 * (attempt + 1))


def main():
    import cv2
    import dlib

    parser = argparse.ArgumentParser()
    parser.add_argument("--server", default="http://localhost:5000")
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--model", default="shape_predictor_68_face_landmarks.dat")
    args = parser.parse_args()

    find_faces = dlib.get_frontal_face_detector()
    find_landmarks = dlib.shape_predictor(args.model)
    camera = cv2.VideoCapture(args.camera)
    if not camera.isOpened():
        raise SystemExit("Could not open the camera")

    state, throttle, outbox = DrowsinessState(), Throttle(), queue.Queue(maxsize=50)
    threading.Thread(target=sender, args=(f"{args.server}/eye", outbox), daemon=True).start()
    print("Calibrating: look ahead with your eyes open. Press q to quit.")

    while True:
        ok, frame = camera.read()
        if not ok:
            break
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = find_faces(gray, 0)
        if not faces:
            state.reset_closure()
        else:
            face = max(faces, key=lambda f: f.area())
            shape = find_landmarks(gray, face)
            eyes = [[(shape.part(i).x, shape.part(i).y) for i in eye] for eye in (LEFT_EYE, RIGHT_EYE)]
            ear = sum(eye_aspect_ratio(e) for e in eyes) / 2.0
            now = time.monotonic()
            event = state.update(ear, now)
            if event:
                event["ear"] = round(event["ear"], 3)
                if throttle.should_send(event, now):
                    try:
                        outbox.put_nowait(event)
                    except queue.Full:
                        print("outbox full, update skipped")
            cv2.putText(frame, f"EAR {ear:.2f}", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
        cv2.imshow("Drowsiness detector", frame)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    camera.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
