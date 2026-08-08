import os
import time
import requests

BASE_URL = os.getenv("BASE_URL", "http://127.0.0.1:8000")
API_KEY = os.getenv("API_KEY", "dev-api-key-change-me")
HEADERS = {"X-API-Key": API_KEY}

created = requests.post(
    f"{BASE_URL}/v1/questions",
    headers=HEADERS,
    json={
        "question": "What is the derivative of x^2?",
        "context": "Please explain it for a high-school student.",
        "client_reference": "demo-001",
    },
    timeout=10,
)
created.raise_for_status()
job = created.json()
print("Submitted:", job)

question_id = job["id"]
while True:
    result = requests.get(
        f"{BASE_URL}/v1/questions/{question_id}",
        headers=HEADERS,
        timeout=10,
    )
    result.raise_for_status()
    data = result.json()
    print("Status:", data["status"])
    if data["status"] == "completed":
        print("Answer:", data["answer"])
        break
    time.sleep(5)
