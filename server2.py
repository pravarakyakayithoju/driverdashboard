# Flask and Socket.IO server for the drowsiness dashboard.

import eventlet
eventlet.monkey_patch()

import os
import time
from datetime import datetime
from flask import Flask, request, jsonify, send_from_directory
from flask_socketio import SocketIO

# App initialization
app = Flask(__name__)
app.config['SECRET_KEY'] = 'driver_safety_monitor_secret_key'

# Configure SocketIO for real-time updates
socketio = SocketIO(app,
                    cors_allowed_origins="*",
                    async_mode='eventlet',
                    logger=True,
                    engineio_logger=False)

# Global state variables
latest_eye = {
    "status": "open",
    "duration": 0.0,
    "alert_level": None,
    "alert_type": None,
    "alert_message": None,
    "sensitivity": 1.0,
    "ear_value": 0.0,       # Eye Aspect Ratio
    "timestamp": datetime.now().strftime("%H:%M:%S")
}

eye_statistics = {
    "total_alerts": 0,
    "current_session_start": time.time(),
    "max_closure_time": 0,
    "alert_history": []
}

drivers_data = [
    {"id": 1, "name": "John Driver", "vehicle": "Truck A123", "status": "safe", "location": "Highway I-95", "phone": "+1-555-0101"},
    {"id": 2, "name": "Sarah Wilson", "vehicle": "Van B456", "status": "warning", "location": "Route 66", "phone": "+1-555-0102"},
    {"id": 3, "name": "Mike Johnson", "vehicle": "Car C789", "status": "danger", "location": "City Center", "phone": "+1-555-0103"}
]

# Rate limiting (token bucket per client address)
BUCKET_CAPACITY = 10
REFILL_PER_SECOND = 5
buckets = {}


def allow_request(client, now=None):
    now = time.monotonic() if now is None else now
    tokens, last = buckets.get(client, (BUCKET_CAPACITY, now))
    tokens = min(BUCKET_CAPACITY, tokens + (now - last) * REFILL_PER_SECOND)
    allowed = tokens >= 1
    buckets[client] = (tokens - 1 if allowed else tokens, now)
    return allowed


# Static and web routes
@app.route('/static/<path:filename>')
def serve_static(filename):
    return send_from_directory(os.path.join(app.root_path, 'static'), filename)

@app.route('/')
def index():
    return send_from_directory(app.root_path, 'index3.html')

@app.route('/error.mp3')
def alert_sound():
    return send_from_directory(os.path.join(app.root_path, 'static', 'sounds'), 'error.mp3')

@app.route('/test', methods=['GET'])
def test_func():
    return jsonify({"ok": True}), 200


# Post endpoint for raspberry pi (data receiver)
@app.route('/eye', methods=['POST'])
def eye_hook():
    """
    Receives data from Raspberry Pi — includes EAR + eye status.
    Expected JSON:
    {
        "status": "open"/"closed",
        "ear": <float>,
        "duration": <float>,
        "alert_level": "normal"/"warning"/"danger",
        "alert_type": "blink"/"drowsy"/etc,
        "alert_message": "Eyes closed too long",
        "sensitivity": <float>
    }
    """
    if not allow_request(request.remote_addr):
        return jsonify({"error": "Too many requests"}), 429

    try:
        data = request.get_json(force=True)
    except Exception:
        return jsonify({"error": "Invalid JSON"}), 400

    if not data or 'status' not in data:
        return jsonify({"error": "Missing 'status' in data"}), 400

    # Safely parse duration
    try:
        duration = float(data.get("duration", 0.0))
    except (ValueError, TypeError):
        duration = 0.0

    status = str(data.get("status", "unknown")).lower()
    try:
        ear_value = round(float(data.get("ear", 0.0)), 3)
    except (ValueError, TypeError):
        ear_value = 0.0
    previous_level = latest_eye.get("alert_level")

    # Update global state
    latest_eye.update({
        "status": status,
        "duration": duration,
        "alert_level": data.get("alert_level"),
        "alert_type": data.get("alert_type"),
        "alert_message": data.get("alert_message"),
        "sensitivity": data.get("sensitivity", 1.0),
        "ear_value": ear_value,
        "timestamp": datetime.now().strftime("%H:%M:%S")
    })

    # Update statistics
    update_statistics(data, ear_value, previous_level)

    # Emit to all connected dashboards
    socketio.emit('eye_status', latest_eye)
    socketio.emit('statistics_update', eye_statistics)

    print(f"EAR={ear_value:.3f} | Status={latest_eye['status']} | Duration={duration}")
    return jsonify({"ok": True}), 200


# Statistics handler
def update_statistics(data, ear_value, previous_level):
    """Update stats and alert history"""
    level = data.get('alert_level')
    if level in ('warning', 'danger') and level != previous_level:
        eye_statistics["total_alerts"] += 1

    if data.get('status') == 'closed' and data.get('duration', 0) > eye_statistics["max_closure_time"]:
        eye_statistics["max_closure_time"] = data['duration']

    history_entry = {
        "timestamp": datetime.now().strftime("%H:%M:%S"),
        "status": data.get('status'),
        "duration": data.get('duration', 0),
        "ear_value": ear_value,
        "alert_level": data.get('alert_level'),
        "alert_type": data.get('alert_type')
    }

    eye_statistics["alert_history"].append(history_entry)
    eye_statistics["alert_history"] = eye_statistics["alert_history"][-50:]


# Stats & drivers routes
@app.route('/statistics', methods=['GET'])
def get_statistics():
    return jsonify(eye_statistics), 200

@app.route('/reset_stats', methods=['POST'])
def reset_statistics():
    global eye_statistics
    eye_statistics = {
        "total_alerts": 0,
        "current_session_start": time.time(),
        "max_closure_time": 0,
        "alert_history": []
    }
    return jsonify({"ok": True}), 200

@app.route('/drivers', methods=['GET'])
def get_drivers():
    return jsonify(drivers_data), 200


# Socket.io events
@socketio.on('connect')
def handle_connect():
    print(f"Client connected: {request.sid}")
    socketio.emit('eye_status', latest_eye, room=request.sid)
    socketio.emit('statistics_update', eye_statistics, room=request.sid)
    socketio.emit('drivers_update', drivers_data, room=request.sid)

@socketio.on('disconnect')
def handle_disconnect():
    print(f"Client disconnected: {request.sid}")

@socketio.on('sos_emergency')
def handle_sos(data):
    print(f"SOS Emergency received: {data}")
    socketio.emit('sos_alert', {
        'driver_id': data.get('driver_id'),
        'timestamp': data.get('timestamp'),
        'location': data.get('location'),
        'emergency': True
    })

@socketio.on('message')
def handle_message(data):
    print(f"Message received: {data}")
    socketio.emit('message', data)


# Main
if __name__ == '__main__':
    print("Starting Driver Monitoring Dashboard on http://0.0.0.0:5000")
    print("Socket.IO server ready for connections")
    socketio.run(app, host='0.0.0.0', port=5000, debug=False)
