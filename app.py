from flask import Flask, request, jsonify
import requests
import os
import traceback
from datetime import datetime

app = Flask(__name__)

API_KEY = os.getenv("RS_API_KEY")
BASE_URL = "https://cdbg.repairshopr.com/api/v1"

TARGET_STATUS = "CUSTOMER REPLY"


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
    if "in progress" in status or "working" in status:
        return "currently being worked on"

    return raw_status or "in progress"


def add_ticket_comment(ticket_id, phone, customer_message):
    comment_body = (
        "AI CALL NOTE:\n"
        f"Customer called asking about repair status.\n"
        f"Verified by phone number: {phone}\n"
        f"Customer message: {customer_message or 'Status request only'}\n"
        f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
        "AI provided a basic customer-facing status and marked ticket as CUSTOMER REPLY for technician review."
    )

    res = requests.post(
        f"{BASE_URL}/tickets/{ticket_id}/comment",
        params={"api_key": API_KEY},
        json={
            "subject": "AI Phone Call",
            "body": comment_body,
            "hidden": True
        },
        timeout=10
    )

    return res.status_code in [200, 201], res.text


def update_ticket_status(ticket_id):
    # RepairShopr commonly accepts ticket updates via PUT /tickets/{id}
    res = requests.put(
        f"{BASE_URL}/tickets/{ticket_id}",
        params={"api_key": API_KEY},
        json={
            "ticket": {
                "status": TARGET_STATUS
            }
        },
        timeout=10
    )

    return res.status_code in [200, 201], res.text


@app.route("/check-status", methods=["POST"])
def check_status():
    try:
        data = request.get_json(silent=True) or {}

        phone = clean_phone(data.get("phone", ""))
        customer_message = data.get("message", "")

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

        # 1. Find customer
        customer_res = requests.get(
            f"{BASE_URL}/customers",
            params={"api_key": API_KEY, "query": phone},
            timeout=10
        )

        if customer_res.status_code != 200:
            return jsonify({
                "status": "I could not access the repair system right now. A team member will need to follow up."
            })

        customers = customer_res.json().get("customers", [])

        if not customers:
            return jsonify({
                "status": "I could not find a customer under that phone number. Please confirm the phone number or wait for a team member to follow up."
            })

        customer_id = customers[0].get("id")

        # 2. Find tickets
        ticket_res = requests.get(
            f"{BASE_URL}/tickets",
            params={"api_key": API_KEY, "customer_id": customer_id},
            timeout=10
        )

        if ticket_res.status_code != 200:
            return jsonify({
                "status": "I found the customer, but I could not access the ticket status right now. A team member will follow up."
            })

        tickets = ticket_res.json().get("tickets", [])

        if not tickets:
            return jsonify({
                "status": "I found the customer, but I do not see an active repair ticket. A team member can confirm this for you."
            })

        # Most recent ticket returned first
        ticket = tickets[0]
        ticket_id = ticket.get("id")
        raw_status = ticket.get("status", "in progress")
        subject = ticket.get("subject", "your device")

        safe_status = customer_friendly_status(raw_status)

        # 3. Add internal comment
        comment_ok, comment_response = add_ticket_comment(ticket_id, phone, customer_message)

        # 4. Change ticket status to CUSTOMER REPLY
        status_ok, status_response = update_ticket_status(ticket_id)

        if not comment_ok:
            print("Comment failed:", comment_response)

        if not status_ok:
            print("Status update failed:", status_response)

        # 5. Return customer-facing response
        if status_ok:
            return jsonify({
                "status": f"I found the ticket for {subject}. The current status is {safe_status}. I also marked the ticket for technician review, so someone can follow up if more detail is needed."
            })

        return jsonify({
            "status": f"I found the ticket for {subject}. The current status is {safe_status}. I could not mark it for technician review, but a team member can still follow up."
        })

    except Exception as e:
        print("ERROR:", str(e))
        print(traceback.format_exc())
        return jsonify({
            "status": "I’m sorry, I could not check the repair status right now. I can take your information and have someone follow up."
        })
