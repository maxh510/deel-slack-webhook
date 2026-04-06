from flask import Flask, request, jsonify
import requests
import os
from datetime import datetime
import pytz

app = Flask(__name__)

# Environment variables
SLACK_WEBHOOK_URL = os.environ.get("SLACK_WEBHOOK_URL")
DEEL_API_TOKEN = os.environ.get("DEEL_API_TOKEN")
SLACK_BOT_TOKEN = os.environ.get("SLACK_BOT_TOKEN")
SLACK_CHANNEL = "project_janu_time"

DEEL_HEADERS = {
    "Authorization": f"Bearer {DEEL_API_TOKEN}",
    "Content-Type": "application/json"
}


def format_time(timezone_str="America/Los_Angeles"):
    """Get current time formatted to match existing Slack clock-in style."""
    tz = pytz.timezone(timezone_str)
    now = datetime.now(tz)
    time_str = now.strftime("%I:%M %p %Z")
    date_str = now.strftime("%m/%d/%Y")
    return time_str, date_str


def post_to_slack(message):
    """Post a message to the Slack channel."""
    if not SLACK_WEBHOOK_URL:
        print("ERROR: SLACK_WEBHOOK_URL not set")
        return False
    payload = {"text": message}
    response = requests.post(SLACK_WEBHOOK_URL, json=payload)
    if response.status_code != 200:
        print(f"Slack error {response.status_code}: {response.text}")
        return False
    return True


def get_slack_user_email(user_id):
    """Get the email address of a Slack user by their user ID."""
    if not SLACK_BOT_TOKEN:
        print("ERROR: SLACK_BOT_TOKEN not set")
        return None
    response = requests.get(
        "https://slack.com/api/users.info",
        headers={"Authorization": f"Bearer {SLACK_BOT_TOKEN}"},
        params={"user": user_id}
    )
    data = response.json()
    if data.get("ok"):
        return data["user"]["profile"].get("email")
    print(f"Could not get Slack user email: {data}")
    return None


def get_deel_worker_by_email(email):
    """Find a Deel worker/contractor by their work email using the people endpoint."""
    # Try /people endpoint first
    response = requests.get(
        "https://api.letsdeel.com/rest/v2/people",
        headers=DEEL_HEADERS
    )
    print(f"People endpoint status: {response.status_code}")
    if response.status_code == 200:
        people = response.json().get("data", [])
        print(f"Total people found: {len(people)}")
        if people:
            print(f"FIRST PERSON KEYS: {list(people[0].keys()) if isinstance(people[0], dict) else people[0]}")
        for person in people:
            if not isinstance(person, dict):
                continue
            personal_email = person.get("email", "")
            work_email = person.get("work_email", "")
            print(f"Checking personal: {personal_email} / work: {work_email} against {email}")
            if personal_email.lower() == email.lower() or work_email.lower() == email.lower():
                first = person.get("first_name", "")
                last = person.get("last_name", "")
                name = f"{first} {last}".strip() or person.get("name", "Unknown")
                contract_id = person.get("contract_id") or person.get("id")
                return {
                    "contract_id": contract_id,
                    "name": name,
                    "email": email
                }

    # Fallback: try /contracts with worker details included
    response = requests.get(
        "https://api.letsdeel.com/rest/v2/contracts?include=worker",
        headers=DEEL_HEADERS
    )
    print(f"Contracts endpoint status: {response.status_code}")
    if response.status_code != 200:
        print(f"Deel API error: {response.status_code} {response.text}")
        return None

    contracts = response.json().get("data", [])
    print(f"Total contracts found: {len(contracts)}")
    for contract in contracts:
        if not isinstance(contract, dict):
            continue
        worker = contract.get("worker") or {}
        if not isinstance(worker, dict):
            continue
        personal_email = worker.get("email", "")
        work_email = worker.get("work_email", "") or contract.get("work_email", "")
        print(f"Checking personal: {personal_email} / work: {work_email} against {email}")
        if personal_email.lower() == email.lower() or work_email.lower() == email.lower():
            first = worker.get("first_name", "")
            last = worker.get("last_name", "")
            name = f"{first} {last}".strip() or worker.get("name", "Unknown")
            return {
                "contract_id": contract.get("id"),
                "name": name,
                "email": email
            }
    print(f"No Deel worker found for email: {email}")
    return None


def start_deel_tracking(contract_id):
    """Start time tracking in Deel for a contractor."""
    response = requests.post(
        f"https://api.letsdeel.com/rest/v2/contracts/{contract_id}/time-trackings",
        headers=DEEL_HEADERS,
        json={"type": "start"}
    )
    print(f"Deel start tracking response: {response.status_code} {response.text}")
    return response.status_code in (200, 201)


def stop_deel_tracking(contract_id):
    """Stop time tracking in Deel for a contractor."""
    response = requests.post(
        f"https://api.letsdeel.com/rest/v2/contracts/{contract_id}/time-trackings",
        headers=DEEL_HEADERS,
        json={"type": "stop"}
    )
    print(f"Deel stop tracking response: {response.status_code} {response.text}")
    return response.status_code in (200, 201)


def start_deel_break(contract_id):
    """Start a break in Deel for a contractor."""
    response = requests.post(
        f"https://api.letsdeel.com/rest/v2/contracts/{contract_id}/time-trackings",
        headers=DEEL_HEADERS,
        json={"type": "break_start"}
    )
    print(f"Deel break start response: {response.status_code} {response.text}")
    return response.status_code in (200, 201)


def end_deel_break(contract_id):
    """End a break in Deel for a contractor."""
    response = requests.post(
        f"https://api.letsdeel.com/rest/v2/contracts/{contract_id}/time-trackings",
        headers=DEEL_HEADERS,
        json={"type": "break_end"}
    )
    print(f"Deel break end response: {response.status_code} {response.text}")
    return response.status_code in (200, 201)


def get_deel_tracking_status(contract_id):
    """Get current time tracking status for a contractor."""
    response = requests.get(
        f"https://api.letsdeel.com/rest/v2/contracts/{contract_id}/time-trackings",
        headers=DEEL_HEADERS
    )
    print(f"Deel status response: {response.status_code} {response.text}")
    if response.status_code == 200:
        return response.json()
    return None


def get_worker_from_slack(user_id):
    """Helper to get email and Deel worker from a Slack user ID."""
    email = get_slack_user_email(user_id)
    if not email:
        return None, None
    worker = get_deel_worker_by_email(email)
    return email, worker


@app.route("/slack/clock-in", methods=["POST"])
def clock_in():
    user_id = request.form.get("user_id")
    channel = request.form.get("channel_name", "")

    if channel != SLACK_CHANNEL:
        return jsonify({"text": "Clock-in commands only work in #project_janu_time"}), 200

    email, worker = get_worker_from_slack(user_id)
    if not worker:
        return jsonify({"text": "Could not find your Deel profile. Please contact Max."}), 200

    success = start_deel_tracking(worker["contract_id"])
    time_str, date_str = format_time()
    name = worker["name"]

    if success:
        post_to_slack(f"🟢 {name} clocked in at {time_str} on {date_str}")
        return jsonify({"text": f"You're clocked in at {time_str}. Have a great shift!"}), 200
    else:
        return jsonify({"text": "Could not start tracking in Deel. Please contact Max."}), 200


@app.route("/slack/clock-out", methods=["POST"])
def clock_out():
    user_id = request.form.get("user_id")
    channel = request.form.get("channel_name", "")

    if channel != SLACK_CHANNEL:
        return jsonify({"text": "Clock-out commands only work in #project_janu_time"}), 200

    email, worker = get_worker_from_slack(user_id)
    if not worker:
        return jsonify({"text": "Could not find your Deel profile. Please contact Max."}), 200

    success = stop_deel_tracking(worker["contract_id"])
    time_str, date_str = format_time()
    name = worker["name"]

    if success:
        post_to_slack(f"🔴 {name} clocked out at {time_str} on {date_str}")
        return jsonify({"text": f"You're clocked out at {time_str}. Good work today!"}), 200
    else:
        return jsonify({"text": "Could not stop tracking in Deel. Please contact Max."}), 200


@app.route("/slack/break-start", methods=["POST"])
def break_start():
    user_id = request.form.get("user_id")
    channel = request.form.get("channel_name", "")

    if channel != SLACK_CHANNEL:
        return jsonify({"text": "Break commands only work in #project_janu_time"}), 200

    email, worker = get_worker_from_slack(user_id)
    if not worker:
        return jsonify({"text": "Could not find your Deel profile. Please contact Max."}), 200

    success = start_deel_break(worker["contract_id"])
    time_str, date_str = format_time()
    name = worker["name"]

    if success:
        post_to_slack(f"🟡 {name} started a break at {time_str} on {date_str}")
        return jsonify({"text": f"Enjoy your break! Started at {time_str}."}), 200
    else:
        return jsonify({"text": "Could not start break in Deel. Please contact Max."}), 200


@app.route("/slack/break-end", methods=["POST"])
def break_end():
    user_id = request.form.get("user_id")
    channel = request.form.get("channel_name", "")

    if channel != SLACK_CHANNEL:
        return jsonify({"text": "Break commands only work in #project_janu_time"}), 200

    email, worker = get_worker_from_slack(user_id)
    if not worker:
        return jsonify({"text": "Could not find your Deel profile. Please contact Max."}), 200

    success = end_deel_break(worker["contract_id"])
    time_str, date_str = format_time()
    name = worker["name"]

    if success:
        post_to_slack(f"🟢 {name} returned from break at {time_str} on {date_str}")
        return jsonify({"text": f"Welcome back! Break ended at {time_str}."}), 200
    else:
        return jsonify({"text": "Could not end break in Deel. Please contact Max."}), 200


@app.route("/slack/clock-status", methods=["POST"])
def clock_status():
    user_id = request.form.get("user_id")

    email, worker = get_worker_from_slack(user_id)
    if not worker:
        return jsonify({"text": "Could not find your Deel profile. Please contact Max."}), 200

    status_data = get_deel_tracking_status(worker["contract_id"])
    time_str, date_str = format_time()

    if status_data:
        current = status_data.get("data", {})
        state = current.get("state", "unknown")

        if state == "working":
            started = current.get("started_at", "")
            return jsonify({"text": f"🟢 You are currently clocked in. Shift started at {started}."}), 200
        elif state == "on_break":
            return jsonify({"text": f"🟡 You are currently on a break."}), 200
        elif state == "stopped":
            return jsonify({"text": f"🔴 You are currently clocked out."}), 200
        else:
            return jsonify({"text": f"Could not determine your current status. Please contact Max."}), 200
    else:
        return jsonify({"text": "Could not retrieve your status from Deel. Please contact Max."}), 200


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "running"}), 200


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
