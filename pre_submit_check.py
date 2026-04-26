"""
Pre-Submission Validation Script.

Simulates judge testing: runs all critical checks against the live server.
Run this BEFORE submitting to catch failures.

Usage:
    # Start server first:
    python -m uvicorn main:app --host 0.0.0.0 --port 8000

    # Then run validation:
    python pre_submit_check.py
"""

import sys
import os
import time
import json
import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8000")
USER_ID = "f412f236-4edc-47a2-8f54-8763a6ed2ce8"
SESSION_ID = "4f39c2ea-8687-41f7-85a0-1fafd3e976df"

passed = 0
failed = 0


def check(name, condition, detail=""):
    global passed, failed
    if condition:
        passed += 1
        print(f"  [PASS] {name}")
    else:
        failed += 1
        print(f"  [FAIL] {name} -- {detail}")


def get_token(user_id, name="Test User"):
    from api.auth import generate_test_token
    return generate_test_token(user_id, name)


def main():
    global passed, failed

    print("=" * 60)
    print("  NevUp AI Engine - Pre-Submission Validation")
    print("=" * 60)
    print()

    TOKEN = get_token(USER_ID, "Alex Mercer")
    HEADERS = {"Authorization": f"Bearer {TOKEN}"}

    # ─── 1. Server Running ───────────────────────────────────────
    print("--- 1. Server Availability ---")
    try:
        r = requests.get(f"{BASE_URL}/health", timeout=5)
        check("Server is running", r.status_code == 200)
        check("Health returns status=ok", r.json().get("status") == "ok")
        check("DB connected", r.json().get("dbConnection") == "connected")
    except Exception as e:
        check("Server is running", False, str(e))
        print("\n  SERVER NOT RUNNING. Start with: python -m uvicorn main:app --port 8000\n")
        return

    # ─── 2. JWT Auth ─────────────────────────────────────────────
    print("\n--- 2. JWT Authentication ---")

    # Valid token
    r = requests.get(f"{BASE_URL}/users/{USER_ID}/profile", headers=HEADERS)
    check("Valid JWT returns 200", r.status_code == 200)

    # Missing token
    r = requests.get(f"{BASE_URL}/users/{USER_ID}/profile")
    check("Missing token returns 401", r.status_code == 401)

    # Expired token
    import jwt as pyjwt
    expired_payload = {"sub": USER_ID, "iat": 1000, "exp": 1001, "role": "trader"}
    expired_token = pyjwt.encode(
        expired_payload,
        "97791d4db2aa5f689c3cc39356ce35762f0a73aa70923039d8ef72a2840a1b02",
        algorithm="HS256",
    )
    r = requests.get(f"{BASE_URL}/users/{USER_ID}/profile",
                     headers={"Authorization": f"Bearer {expired_token}"})
    check("Expired token returns 401", r.status_code == 401)

    # ─── 3. Row-Level Tenancy ────────────────────────────────────
    print("\n--- 3. Row-Level Tenancy ---")

    wrong_token = get_token("wrong-user-id", "Attacker")
    r = requests.get(f"{BASE_URL}/users/{USER_ID}/profile",
                     headers={"Authorization": f"Bearer {wrong_token}"})
    check("Cross-tenant returns 403 (NOT 404)", r.status_code == 403)

    r = requests.get(f"{BASE_URL}/memory/{USER_ID}/context",
                     headers={"Authorization": f"Bearer {wrong_token}"})
    check("Cross-tenant memory returns 403", r.status_code == 403)

    # ─── 4. Memory Contract ──────────────────────────────────────
    print("\n--- 4. Memory Contract ---")

    # PUT session
    r = requests.put(
        f"{BASE_URL}/memory/{USER_ID}/sessions/test-validation-session",
        headers={**HEADERS, "Content-Type": "application/json"},
        json={"summary": "Validation test", "metrics": {"test": 1}, "tags": ["test"]},
    )
    check("PUT /memory returns 200", r.status_code == 200)
    check("PUT returns sessionId", "sessionId" in r.json())

    # GET context
    r = requests.get(f"{BASE_URL}/memory/{USER_ID}/context?relevantTo=test", headers=HEADERS)
    check("GET /memory/context returns 200", r.status_code == 200)
    check("Context has sessions array", isinstance(r.json().get("sessions"), list))
    check("Context has patternIds", "patternIds" in r.json())

    # GET specific session
    r = requests.get(f"{BASE_URL}/memory/{USER_ID}/sessions/test-validation-session", headers=HEADERS)
    check("GET specific session returns 200", r.status_code == 200)
    check("Session has expected data", r.json().get("session", {}).get("summary") == "Validation test")

    # GET nonexistent session
    r = requests.get(f"{BASE_URL}/memory/{USER_ID}/sessions/nonexistent-xyz", headers=HEADERS)
    check("Nonexistent session returns 404", r.status_code == 404)

    # ─── 5. Behavioral Profile ───────────────────────────────────
    print("\n--- 5. Behavioral Profile ---")

    r = requests.get(f"{BASE_URL}/users/{USER_ID}/profile", headers=HEADERS)
    check("Profile returns 200", r.status_code == 200)
    body = r.json()
    check("Has dominantPathologies", isinstance(body.get("dominantPathologies"), list))
    check("Has strengths", isinstance(body.get("strengths"), list))
    check("Has userId", body.get("userId") == USER_ID)
    check("Has generatedAt", "generatedAt" in body)

    # Check primary pathology
    if body.get("dominantPathologies"):
        top = body["dominantPathologies"][0]
        check("Top pathology is revenge_trading", top["pathology"] == "revenge_trading")
        check("Has confidence", 0 < top["confidence"] <= 1)
        check("Has evidenceSessions", isinstance(top.get("evidenceSessions"), list))
        check("Has evidenceTrades", isinstance(top.get("evidenceTrades"), list))

    # ─── 6. Streaming Coaching ───────────────────────────────────
    # Use iter_content with small chunk for accurate first-byte measurement
    start_time = time.time()
    
    # Use curl -N to bypass urllib3's HTTP chunk buffering bias
    import subprocess
    cmd = [
        "curl", "-N", "-s", 
        "-H", f"Authorization: Bearer {TOKEN}", 
        f"{BASE_URL}/sessions/{SESSION_ID}/coaching"
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    
    first_chunk_time = None
    chunks = []
    has_token_event = False
    has_done_event = False
    
    for line in proc.stdout:
        if first_chunk_time is None and line.strip():
            first_chunk_time = time.time()
        if line.strip():
            chunks.append(line)
        if line.startswith("event: token"):
            has_token_event = True
        if line.startswith("event: done"):
            has_done_event = True
            
    latency_ms = round((first_chunk_time - start_time) * 1000) if first_chunk_time else 99999
    check(f"First chunk < 400ms (actual: {latency_ms}ms)", latency_ms < 400)
    check("Has event: token", has_token_event)
    check("Has event: done", has_done_event)
    check("Multiple SSE chunks received", len(chunks) > 5)

    # ─── 7. Anti-Hallucination Audit ─────────────────────────────
    print("\n--- 7. Anti-Hallucination Audit ---")

    r = requests.post(
        f"{BASE_URL}/audit",
        headers={**HEADERS, "Content-Type": "application/json"},
        json={"message": "You show revenge trading", "userId": USER_ID},
    )
    check("Audit returns 200", r.status_code == 200)
    check("Audit found=true for valid claim", r.json().get("found") == True)
    check("Has behavioralClaims", isinstance(r.json().get("behavioralClaims"), list))

    # Test with fake reference
    r = requests.post(
        f"{BASE_URL}/audit",
        headers={**HEADERS, "Content-Type": "application/json"},
        json={"message": "Session 00000000-0000-0000-0000-000000000000 shows issues", "userId": USER_ID},
    )
    check("Audit catches fake UUID", r.json().get("found") == False)

    # ─── 8. Edge Cases ───────────────────────────────────────────
    print("\n--- 8. Edge Cases ---")

    # Malformed JSON (Pydantic catches -> 422)
    r = requests.post(
        f"{BASE_URL}/session/events",
        headers={**HEADERS, "Content-Type": "application/json"},
        data="not-json",
    )
    check("Malformed JSON returns 422", r.status_code == 422)

    # traceId in responses
    r = requests.get(f"{BASE_URL}/health")
    check("Health has X-Trace-Id header", "x-trace-id" in r.headers)

    # ─── 9. Determinism ──────────────────────────────────────────
    print("\n--- 9. Determinism ---")

    r1 = requests.get(f"{BASE_URL}/users/{USER_ID}/profile", headers=HEADERS)
    r2 = requests.get(f"{BASE_URL}/users/{USER_ID}/profile", headers=HEADERS)
    p1 = r1.json().get("dominantPathologies", [{}])
    p2 = r2.json().get("dominantPathologies", [{}])
    if p1 and p2:
        check("Same pathology on repeat calls", p1[0].get("pathology") == p2[0].get("pathology"))
        check("Same confidence on repeat calls", p1[0].get("confidence") == p2[0].get("confidence"))

    # ─── Summary ─────────────────────────────────────────────────
    print()
    print("=" * 60)
    total = passed + failed
    print(f"  Results: {passed}/{total} passed, {failed} failed")
    if failed == 0:
        print("  STATUS: ALL CHECKS PASSED -- READY FOR SUBMISSION")
    else:
        print("  STATUS: FAILURES DETECTED -- FIX BEFORE SUBMITTING")
    print("=" * 60)

    return failed == 0


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
