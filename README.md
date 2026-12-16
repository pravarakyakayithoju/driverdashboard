# Driver drowsiness detection

A camera watches the driver's eyes. If they stay closed for too long, a web dashboard shows an alert and plays a sound.

I built this on a Raspberry Pi, which worked out the Eye Aspect Ratio (EAR) on the device and sent the result to a Flask server.

## The lag problem

The Pi has a very basic chip. When the system ran continuously, it lagged and dropped alerts. I fixed this with rate limiting, so updates are no longer sent for every frame.

I no longer have the Pi or its script. I recreated `detector_pi.py` and updated `server2.py` in December 2026.

## How it fits together

```
camera -> detector_pi.py -> (HTTP POST /eye) -> server2.py -> (Socket.IO) -> index3.html
          Raspberry Pi                          Flask server                dashboard
```

The video stays on the Pi. Only the eye status, closed duration, alert level and EAR are sent.

## How it works

1. **Find the eyes.** dlib finds the face and marks 68 points on it. Six points outline each eye.
2. **Calculate EAR.** For eye points p1 to p6:

   ```
   EAR = (|p2 - p6| + |p3 - p5|) / (2 * |p1 - p4|)
   ```

   This is the eye's height compared with its width, so it drops when the eye closes. The two eyes are averaged.
3. **Decide open or closed.** Below 0.25 counts as closed.
4. **Time the closure.** The Pi tracks how long the eyes have been closed. From 2 seconds the update is marked `danger`.
5. **Show it.** The server passes each update to the dashboard, which raises an alert after 10 seconds of closure by default. The slider changes this from 5 to 20 seconds. There is also a manual SOS button.

## Rate limiting

**On the Pi:** a change in state is sent at once. If nothing has changed, it sends at most one update every 0.5 seconds.

**On the server:** each client can make at most 10 requests to `/eye` in any one second. Extra requests get `429 Too many requests`.

## API

`POST /eye`

```json
{"status": "closed", "duration": 2.4, "alert_level": "danger", "ear": 0.17}
```

Other routes: `GET /statistics`, `POST /reset_stats`, `GET /drivers` and `GET /test`.

## Running it

Download `shape_predictor_68_face_landmarks.dat.bz2` from http://dlib.net/files/ and extract it into this folder.

```
pip install -r requirements.txt
pip install opencv-python dlib requests
python server2.py
```

Open http://localhost:5000 on the same machine, then in a second terminal:

```
python detector_pi.py
```

If the detector runs on a separate Pi, change `SERVER_URL` in `detector_pi.py` to the server's IP address.

## Limitations

- The drivers on the dashboard are sample data.
- It needs a well lit, front view of the face.
- The 0.25 threshold is fixed, so it may not suit every driver.
- The "Total Alerts" counter on the dashboard does not increase yet.
- History is kept in memory and is lost when the server restarts.

## Publication

"A Privacy-Preserving Driver Safety Monitoring System using Eye Aspect Ratio and Edge Computing", JIIS, Vol. 11, Issue 3, 2026. [Read it here](https://matjournals.net/engineering/index.php/JIIS/article/view/4048).
