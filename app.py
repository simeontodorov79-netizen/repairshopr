from flask import Flask, request, jsonify
import requests
import os
import traceback
from datetime import datetime

app = Flask(__name__)

API_KEY = os.getenv("RS_API_KEY")
BASE_URL = "https://cdbg.repairshopr.com/api/v1"

TARGET_STATUS = "Customer Reply"


@app.route("/", methods=["GET"])
def home():
    return "CDBG RepairShopr backend is running"


@app.route("/check-status", methods=["GET"])
def check_status_get():
    return jsonify({
        "status": "This endpoint is working. Please use POST with a phone number."
    })


def clean_phone(phone):
    return "".join(filter(str.isdigit, phone or ""))


def to_bool(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ["true", "yes", "1", "callback", "follow up", "follow-up"]
    return False


def customer_friendly_status(raw_status):
    status = (raw_status or "").lower()

    if "customer reply" in status:
        return "marked for technician follow-up"
    if "resolved" in status or "complete" in status:
        return "ready for pickup or completed"
    if "waiting" in status and "part" in status:
        return "waiting on parts"
    if "diagnostic" in status or "diagnosis" in status:
        return "currently being diagnosed"
    if "adr" in status:
        return "in advanced diagnostics"
    if "in progress" in status or "working" in status:
        return "currently being worked on"

    return raw_status or "in progress"


def add_ticket_comment(ticket_id, phone, customer_message, callback_requested):
    if callback_requested:
        action_line = "Customer requested technician follow-up. Ticket was marked as Customer Reply."
    else:
        action_line = "Customer requested status only. AI provided status. No callback requested. Ticket status was not changed."

    comment_body = (
        "AI CALL NOTE:\n"
        "Customer called asking about repair status.\n"
        f"Verified by phone number: {phone}\n"
        f"Customer message: {customer_message or 'Status request only'}\n"
        f"Callback requested: {'YES' if callback_requested else 'NO'}\n"
        f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
        f"{action_line}"
    )

    res = requests.post(
        f"{BASE_URL}/tickets/{ticket_id}/comment",
        params={"api_key": API_KEY},
        data={
            "subject": "AI Phone Call",
            "body": comment_body,
            "hidden": "true"
        },
        timeout=10
    )

    return res.status_code in [200, 201], res.text


def update_ticket_status(ticket_id):
    payloads = [
        {"status": TARGET_STATUS},
        {"ticket": {"status": TARGET_STATUS}},
        {"ticket[status]": TARGET_STATUS},
    ]

    last_response = ""

    for payload in payloads:
        res = requests.put(
            f"{BASE_URL}/tickets/{ticket_id}",
            params={"api_key": API_KEY},
            json=payload,
            timeout=10
        )

        if res.status_code in [200, 201]:
            return True, res.text

        last_response = f"Status {res.status_code}: {res.text}"

    return False, last_response


@app.route("/check-status", methods=["POST"])
def check_status():
    try:
        data = request.get_json(silent=True) or {}

        phone = clean_phone(data.get("phone", ""))
        customer_message = data.get("message", "")
        callback_requested = to_bool(data.get("callback_requested", False))

        if not phone:
            return jsonify({
                "status": "I need the phone number on the repair ticket before I can check the status."
            })

        if len(phone) < 7:
            return jsonify({
                "status": "That phone number looks incomplete. Please provide the full phone number on the ticket."
            })

        if not API_KEY:
            return jsonify({
                "status": "The repair status system is not configured yet. A team member will need to follow up."
            })

        customer_res = requests.get(
            f"{BASE_URL}/customers",
            params={"api_key": API_KEY, "query": phone},
            timeout=10
        )

        if customer_res.status_code != 200:
            print("Customer search failed:", customer_res.status_code, customer_res.text)
            return jsonify({
                "status": "I could not access the repair system right now. A team member will need to follow up."
            })

        customers = customer_res.json().get("customers", [])

        if not customers:
            return jsonify({
                "status": "I could not find a customer under that phone number. Please confirm the phone number or wait for a team member to follow up."
            })

        customer_id = customers[0].get("id")

        ticket_res = requests.get(
            f"{BASE_URL}/tickets",
            params={"api_key": API_KEY, "customer_id": customer_id},
            timeout=10
        )

        if ticket_res.status_code != 200:
            print("Ticket search failed:", ticket_res.status_code, ticket_res.text)
            return jsonify({
                "status": "I found the customer, but I could not access the ticket status right now. A team member will follow up."
            })

        tickets = ticket_res.json().get("tickets", [])

        if not tickets:
            return jsonify({
                "status": "I found the customer, but I do not see an active repair ticket. A team member can confirm this for you."
            })

        ticket = tickets[0]
        ticket_id = ticket.get("id")
        raw_status = ticket.get("status", "in progress")
        subject = ticket.get("subject", "your device")

        safe_status = customer_friendly_status(raw_status)

        comment_ok, comment_response = add_ticket_comment(
            ticket_id,
            phone,
            customer_message,
            callback_requested
        )

        status_ok = False
        status_response = "Status not changed because callback was not requested."

        if callback_requested:
            status_ok, status_response = update_ticket_status(ticket_id)

        print("Ticket ID:", ticket_id)
        print("Callback requested:", callback_requested)
        print("Comment OK:", comment_ok)
        print("Comment response:", comment_response)
        print("Status OK:", status_ok)
        print("Status response:", status_response)

        if callback_requested:
            if comment_ok and status_ok:
                return jsonify({
                    "status": f"I found the ticket for {subject}. The current status is {safe_status}. I added a note and marked the ticket for technician follow-up."
                })

            if comment_ok and not status_ok:
                return jsonify({
                    "status": f"I found the ticket for {subject}. The current status is {safe_status}. I added a note, but could not mark the ticket for technician follow-up."
                })

        return jsonify({
            "status": f"I found the ticket for {subject}. The current status is {safe_status}. I added a note that you called for an update. No callback was requested."
        })

    except Exception as e:
        print("ERROR:", str(e))
        print(traceback.format_exc())
        return jsonify({
            "status": "I’m sorry, I could not check the repair status right now. I can take your information and have someone follow up."
        })


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=10000)
