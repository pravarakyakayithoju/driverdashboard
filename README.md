# Driver drowsiness detection

A camera watches the driver's eyes. If they stay closed for too long, a web dashboard shows a warning and plays a sound.

I first built this on a Raspberry Pi. I no longer have that Pi or the script that was on it, so I rewrote the detector (`detector.py`) in December 2026. It runs on a laptop webcam too.

## How it works

`detector.py` finds 68 face landmarks with dlib and computes the Eye Aspect Ratio (EAR), which drops when the eyes close. Everyone's eyes are different, so it first watches you with eyes open and sets the threshold at 75% of your normal EAR.

It sends updates to the Flask server (`server2.py`), which pushes them to the dashboard over Socket.IO. The detector sends a change in state right away and otherwise only twice a second. The server also rate limits each client so it can't be flooded.

## Running it

Download `shape_predictor_68_face_landmarks.dat.bz2` from http://dlib.net/files/ and extract it into this folder.

```
pip install -r requirements.txt -r requirements-detector.txt
python server2.py
```

Open http://localhost:5000, then in a second terminal:

```
python detector.py
```

Look straight ahead while it calibrates. Press `q` in the camera window to stop.

To run the detector on a different machine from the server, add `--server http://<server-ip>:5000`.

## Tests

```
pip install pytest
pytest
```

## Limitations

- The drivers listed on the dashboard are sample data.
- It needs a reasonably well lit, front-facing view of the face.
- Alerts and history are kept in memory, so restarting the server clears them.
