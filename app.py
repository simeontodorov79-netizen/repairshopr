from flask import Flask, request, jsonify
import requests
import os
import traceback

app = Flask(__name__)

API_KEY = os.getenv("RS_API_KEY")
BASE_URL = "https://cdbg.repairshopr.com/api/v1"

@app.route("/", methods=["GET"])
def home():
    return "CDBG RepairShopr backend is running"

@app.route("/check-status", methods=["GET"])
def check_status_get():
    return jsonify({
        "status": "This endpoint is working. Please use POST with a phone number."
    })

@app.route("/check-status", methods=["POST"])
def check_status():
    try:
        data = request.get_json(silent=True) or {}
        phone = data.get("phone", "")

        if not phone:
            return jsonify({
                "status": "I need the phone number on the repair ticket before I can check the status."
            })

        # clean phone number
        phone = "".join(filter(str.isdigit, phone))

        if len(phone) < 7:
            return jsonify({
                "status": "That phone number looks incomplete. Please provide the full phone number on the ticket."
            })

        if not API_KEY:
            return jsonify({
                "status": "The repair status system is not configured yet. A team member will need to follow up."
            })

        # Search customer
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

        # Search tickets for customer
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

        ticket = tickets[0]

        raw_status = ticket.get("status", "").lower()

if "resolved" in raw_status or "complete" in raw_status:
    safe_status = "ready for pickup"

elif "in progress" in raw_status or "working" in raw_status:
    safe_status = "currently being worked on"

elif "waiting" in raw_status or "parts" in raw_status:
    safe_status = "waiting on parts"

elif "diagnostic" in raw_status:
    safe_status = "currently being diagnosed"

else:
    safe_status = "in progress"
        ticket_subject = ticket.get("subject", "your device")

        return jsonify({
            "status": f"I found the repair ticket for {ticket_subject}. The current status is {ticket_status}. For more detailed updates, one of our technicians can follow up."
        })

    except Exception as e:
        print("ERROR:", str(e))
        print(traceback.format_exc())
        return jsonify({
            "status": "I’m sorry, I could not check the repair status right now. I can take your information and have someone follow up."
        })
