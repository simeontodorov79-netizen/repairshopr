from flask import Flask, request, jsonify
import requests
import os

app = Flask(__name__)

API_KEY = os.getenv("RS_API_KEY")
BASE_URL = "https://cdbg.repairshopr.com/api/v1"

@app.route("/check-status", methods=["POST"])
def check_status():
    phone = request.json.get("phone")

    if not phone:
        return jsonify({"status": "Please provide a phone number."})

    # Find customer
    res = requests.get(
        f"{BASE_URL}/customers",
        params={"api_key": API_KEY, "query": phone}
    )

    customers = res.json().get("customers", [])

    if not customers:
        return jsonify({"status": "I couldn’t find a repair under that phone number."})

    customer_id = customers[0]["id"]

    # Get tickets
    res = requests.get(
        f"{BASE_URL}/tickets",
        params={"api_key": API_KEY, "customer_id": customer_id}
    )

    tickets = res.json().get("tickets", [])

    if not tickets:
        return jsonify({"status": "No active repairs found."})

    ticket = tickets[0]

    safe_status = ticket.get("status", "in progress")

    return jsonify({
        "status": f"Your device is currently {safe_status}. Our technician will update you soon."
    })

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=10000)
