from flask import Flask, request, jsonify
import requests
import os
from datetime import datetime
import pytz

app = Flask(__name__)

# Load environment variables
SLACK_WEBHOOK_URL = os.environ.get("SLACK_WEBHOOK_URL")
DEEL_WEBHOOK_SECRET = os.environ.get("DEEL_WEBHOOK_SECRET", "")  # optional but recommended


def format_time(iso_timestamp, timezone_str="America/Los_Angeles"):
    """Convert ISO timestamp to a human-readable format matching Slack style."""
    try:
        dt = datetime.fromisoformat(iso_timestamp.replace("Z", "+00:00"))
        tz = pytz.timezone(timezone_str)
        dt_local = dt.astimezone(tz)
        # Format: 08:27 AM PDT
        time_str = dt_local.strftime("%I:%M %p %Z")
        date_str = dt_local.strftime("%m/%d/%Y")
        return time_str, date_str
    except Exception:
        return iso_timestamp, ""


def post_to_slack(message):
    """Send a message to Slack via incoming webhook."""
    if not SLACK_WEBHOOK_URL:
        print("ERROR: SLACK_WEBHOOK_URL not set")
        return False

    payload = {"text": message}
    response = requests.post(SLACK_WEBHOOK_URL, json=payload)

    if response.status_code != 200:
        print(f"Slack error {response.status_code}: {response.text}")
        return False

    return True


@app.route("/webhook", methods=["POST"])
def handle_webhook():
    """Main webhook endpoint that Deel will POST events to."""
    data = request.get_json(silent=True)

    if not data:
        return jsonify({"error": "No data received"}), 400

    event_type = data.get("event", "")
    event_data = data.get("data", {})

    print(f"Received event: {event_type}")
    print(f"Data: {data}")

    # --- CLOCK IN (shift started) ---
    if event_type == "timetracking.started":
        worker_name = event_data.get("worker_name", "Unknown Worker")
        started_at = event_data.get("started_at", "")
        time_str, date_str = format_time(started_at)

        message = f"🟢 {worker_name} clocked in at {time_str} on {date_str}"
        post_to_slack(message)

    # --- BREAK STARTED ---
    elif event_type == "timetracking.break_started":
        worker_name = event_data.get("worker_name", "Unknown Worker")
        started_at = event_data.get("started_at", "")
        time_str, date_str = format_time(started_at)

        message = f"🟡 {worker_name} started a break at {time_str} on {date_str}"
        post_to_slack(message)

    # --- BREAK ENDED ---
    elif event_type == "timetracking.break_ended":
        worker_name = event_data.get("worker_name", "Unknown Worker")
        ended_at = event_data.get("ended_at", "")
        time_str, date_str = format_time(ended_at)

        message = f"🟢 {worker_name} returned from break at {time_str} on {date_str}"
        post_to_slack(message)

    # --- CLOCK OUT (shift ended / timesheet submitted) ---
    elif event_type in ("timetracking.ended", "timesheet.created"):
        worker_name = event_data.get("worker_name", "Unknown Worker")
        ended_at = event_data.get("ended_at") or event_data.get("submitted_at", "")
        time_str, date_str = format_time(ended_at)

        message = f"🔴 {worker_name} clocked out at {time_str} on {date_str}"
        post_to_slack(message)

    else:
        print(f"Unhandled event type: {event_type}")

    # Always return 200 so Deel knows we received it
    return jsonify({"status": "ok"}), 200


@app.route("/health", methods=["GET"])
def health():
    """Health check endpoint so Render knows the app is running."""
    return jsonify({"status": "running"}), 200


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
