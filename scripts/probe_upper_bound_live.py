"""Live probe for the upper-bound day parsing (run against the local service)."""
import json
import urllib.request

URL = "http://127.0.0.1:8000/chat"
TOKEN = "demo-a-local-token"

QUESTIONS = [
    "普通商品签收不到一天，有质量问题能退吗",
    "普通商品签收不到十六天，有质量问题",
    "普通商品签收不到三十天，有质量问题",
    "定制商品签收不到三天，有质量问题",
    "普通商品签收12天，有质量问题",  # regression: exact count still wins
]

for question in QUESTIONS:
    body = json.dumps({"question": question, "dry_run": True}).encode("utf-8")
    request = urllib.request.Request(
        URL,
        data=body,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {TOKEN}"},
    )
    with urllib.request.urlopen(request, timeout=90) as response:
        payload = json.load(response)
    assessment = payload.get("aftersale_assessment") or {}
    print(f"=== {question}")
    print(
        f"    days={assessment.get('days_since_received')} "
        f"upper={assessment.get('stated_days_upper_bound')} "
        f"src={assessment.get('days_source')} "
        f"qwin={assessment.get('quality_claim_within_window')} "
        f"ret={assessment.get('return_without_reason')} "
        f"conflict={assessment.get('days_conflict')}"
    )
    answer = (payload.get("answer") or "").replace("\n", " | ")
    print(f"    answer: {answer[:260]}")
