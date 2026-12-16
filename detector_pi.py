"""Raspberry Pi side of the first version, with rate limiting.

This is a recreation written in December 2026. The script that ran on the Pi is lost.
Needs shape_predictor_68_face_landmarks.dat in this folder.
"""
import math
import time

import cv2
import dlib
import requests

SERVER_URL = "http://localhost:5000/eye"  # use the server's IP when running on the Pi
EAR_THRESHOLD = 0.25
SEND_EVERY = 0.5  # rate limit: seconds between updates when nothing changes

detector = dlib.get_frontal_face_detector()
predictor = dlib.shape_predictor("shape_predictor_68_face_landmarks.dat")


def eye_aspect_ratio(p):
    return (math.dist(p[1], p[5]) + math.dist(p[2], p[4])) / (2.0 * math.dist(p[0], p[3]))


camera = cv2.VideoCapture(0)
closed_since = None
last_sent = 0.0
last_state = None

while True:
    ok, frame = camera.read()
    if not ok:
        break

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    faces = detector(gray, 0)
    if not faces:
        closed_since = None
        continue

    shape = predictor(gray, faces[0])
    points = [(shape.part(i).x, shape.part(i).y) for i in range(68)]
    ear = (eye_aspect_ratio(points[36:42]) + eye_aspect_ratio(points[42:48])) / 2

    now = time.time()
    if ear < EAR_THRESHOLD:
        closed_since = closed_since or now
        status, duration = "closed", now - closed_since
    else:
        closed_since = None
        status, duration = "open", 0.0

    level = "danger" if duration >= 2 else "normal"
    state = (status, level)

    # Rate limiting: send a change at once, otherwise wait for the interval.
    if state != last_state or now - last_sent >= SEND_EVERY:
        last_sent, last_state = now, state
        data = {"status": status, "duration": round(duration, 1), "ear": round(ear, 3),
                "alert_level": level}
        try:
            requests.post(SERVER_URL, json=data, timeout=2)
        except requests.RequestException as error:
            print("could not send:", error)
