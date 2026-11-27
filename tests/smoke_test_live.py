import os
import sys
import json
import time

WORKSPACE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if WORKSPACE_ROOT not in sys.path:
    sys.path.insert(0, WORKSPACE_ROOT)

from fastapi.testclient import TestClient
from app.core.config import settings
settings.TESTING = True

from app.main import app

def run_smoke_test():
    print("=" * 65)
    print("           NEXUS COMPREHENSIVE LIVE SMOKE TEST")
    print("=" * 65)

    client = TestClient(app)

    # 1. Health check
    print("\n[1/12] Testing Health Endpoint (/api/health)...")
    res = client.get("/api/health")
    assert res.status_code == 200, f"Health check failed: {res.text}"
    health_data = res.json()
    print(f"  -> Health OK: status={health_data.get('status')}, version={health_data.get('version')}")

    # 2. Transliteration (Single)
    print("\n[2/12] Testing Single Transliteration (/api/transliterate)...")
    res = client.post("/api/transliterate", json={"text": "namaskara"})
    assert res.status_code == 200, f"Transliteration failed: {res.text}"
    trans_data = res.json()
    print(f"  -> Input: 'namaskara' -> Output: '{trans_data.get('primary_output')}' (confidence: {trans_data.get('confidence')})")

    # 3. Transliteration (Batch)
    print("\n[3/12] Testing Batch Transliteration (/api/transliterate/batch)...")
    res = client.post("/api/transliterate/batch", json={"texts": ["karnataka", "bengaluru", "mysuru"]})
    assert res.status_code == 200, f"Batch transliteration failed: {res.text}"
    batch_data = res.json()
    print(f"  -> Processed {len(batch_data)} batch items:")
    for item in batch_data:
        print(f"     * {item['input_text']} -> {item['primary_output']} ({item['confidence_tier']})")

    # 4. User Sign Up (Frontend Contract)
    print("\n[4/12] Testing User Sign Up (/api/auth/signup)...")
    test_email = f"smoketest_{int(time.time())}@nexus.ai"
    signup_payload = {
        "username": "SmokeTester",
        "email": test_email,
        "password": "Password123!",
        "confirm_password": "Password123!"
    }
    res = client.post("/api/auth/signup", json=signup_payload)
    assert res.status_code == 201, f"Signup failed: {res.text}"
    signup_data = res.json()
    print(f"  -> Signup successful for {test_email} (username: {signup_data.get('username')})")

    # 5. 6-Digit Email Code Verification (/api/auth/verify)
    print("\n[5/12] Testing Email Verification Code (/api/auth/verify)...")
    # Retrieve the code stored in DB
    import asyncio
    from app.db.database import db
    code_record = asyncio.run(db.fetch_one("SELECT token FROM email_verifications WHERE email = ?", (test_email,)))
    code = code_record["token"] if code_record else "123456"
    print(f"  -> Retrieved 6-digit verification code from DB: {code}")

    res_verify = client.post("/api/auth/verify", json={"email": test_email, "code": code})
    assert res_verify.status_code == 200, f"Verify failed: {res_verify.text}"
    auth_session = res_verify.json()
    token = auth_session["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    print(f"  -> Verified successfully! Access Token issued (length: {len(token)})")

    # 6. User Login (/api/auth/login)
    print("\n[6/12] Testing User Login by Email & Username (/api/auth/login)...")
    res_login_email = client.post("/api/auth/login", json={"identifier": test_email, "password": "Password123!"})
    assert res_login_email.status_code == 200, f"Login by email failed: {res_login_email.text}"
    print("  -> Login by email: OK")

    res_login_user = client.post("/api/auth/login", json={"identifier": "SmokeTester", "password": "Password123!"})
    assert res_login_user.status_code == 200, f"Login by username failed: {res_login_user.text}"
    print("  -> Login by username: OK")

    # 7. Authenticated User Profile (/api/auth/me)
    print("\n[7/12] Testing Profile Fetch & Update (/api/auth/me & /api/auth/profile/update)...")
    res_me = client.get("/api/auth/me", headers=headers)
    assert res_me.status_code == 200, f"Get me failed: {res_me.text}"
    print(f"  -> Current user: {res_me.json().get('user', {}).get('full_name')} ({res_me.json().get('user', {}).get('email')})")

    res_up = client.post("/api/auth/profile/update", json={"new_username": "SmokeTesterV2"}, headers=headers)
    assert res_up.status_code == 200, f"Update username failed: {res_up.text}"
    print(f"  -> Updated username to: {res_up.json().get('user', {}).get('full_name')}")

    # 8. Chat History Persistence (/api/history)
    print("\n[8/12] Testing Chat History Persistence (/api/history)...")
    msg_payload = {
        "input_text": "bengaluru shubhadina",
        "transliterated_text": "ಬೆಂಗಳೂರು ಶುಭದಿನ",
        "confidence": 0.94,
        "confidence_tier": "high"
    }
    res_save_msg = client.post("/api/history", json=msg_payload, headers=headers)
    assert res_save_msg.status_code == 201, f"Save chat failed: {res_save_msg.text}"

    res_get_history = client.get("/api/history", headers=headers)
    assert res_get_history.status_code == 200, f"Get history failed: {res_get_history.text}"
    history_items = res_get_history.json()
    assert len(history_items) >= 1, "Expected at least 1 history item"
    print(f"  -> Persisted chat message successfully (Total items in history: {len(history_items)})")

    # 9. Saved Phrases (/api/phrases)
    print("\n[9/12] Testing Saved Phrases (/api/phrases)...")
    phrase_payload = {
        "kannada_text": "ಶುಭೋದಯ",
        "english_text": "Good morning",
        "category": "greetings"
    }
    res_phrase = client.post("/api/phrases", json=phrase_payload, headers=headers)
    assert res_phrase.status_code == 201, f"Save phrase failed: {res_phrase.text}"
    phrase_id = res_phrase.json()["id"]

    res_get_phrases = client.get("/api/phrases", headers=headers)
    assert res_get_phrases.status_code == 200
    print(f"  -> Saved phrase OK. Retrieved {len(res_get_phrases.json())} phrase(s)")

    # 10. User Settings (/api/settings)
    print("\n[10/12] Testing User Settings Persistence (/api/settings)...")
    settings_payload = {
        "theme": "dark",
        "keyboard_layout": "kannada_standard",
        "auto_transliterate": True,
        "confidence_threshold": 0.85
    }
    res_set = client.post("/api/settings", json=settings_payload, headers=headers)
    assert res_set.status_code == 200

    res_get_set = client.get("/api/settings", headers=headers)
    assert res_get_set.status_code == 200
    assert res_get_set.json()["theme"] == "dark"
    print("  -> User settings persisted and reloaded: OK")

    # 11. Empirical Benchmark Evaluation Metrics (/api/evaluation/metrics)
    print("\n[11/12] Testing Evaluation Metrics API (/api/evaluation/metrics)...")
    res_eval = client.get("/api/evaluation/metrics")
    assert res_eval.status_code == 200, f"Evaluation API failed: {res_eval.text}"
    eval_data = res_eval.json()
    m = eval_data.get("metrics", {})
    print(f"  -> Benchmark Report loaded: CER={m.get('character_error_rate_pct')}%, Top-1 Accuracy={m.get('exact_match_top1_pct')}%, p50={m.get('latency_p50_ms')}ms")

    # 12. Real-Time WebSocket Streaming Stages (/ws/transliterate)
    print("\n[12/12] Testing Real-Time WebSocket Stages (/ws/transliterate)...")
    with client.websocket_connect("/ws/transliterate") as ws:
        ws.send_text(json.dumps({"text": "namaskara karnataka"}))
        events_received = []
        while True:
            raw_event = ws.receive_text()
            event = json.loads(raw_event)
            events_received.append(event)
            if event.get("type") == "done":
                break

        stage_names = [e.get("name") for e in events_received if e.get("type") == "stage"]
        tokens_emitted = [e.get("kannada") for e in events_received if e.get("type") == "token"]
        print(f"  -> WebSocket Event Stream OK! Received {len(events_received)} events:")
        print(f"     * Stages reached : {stage_names}")
        print(f"     * Tokens emitted : {tokens_emitted}")
        print(f"     * Done event     : totalMs={events_received[-1].get('totalMs')}ms")

    print("\n" + "=" * 65)
    print("  >>> ALL 12 LIVE ENDPOINTS & SERVICES PASSED SMOKE TEST! <<<")
    print("=" * 65)

if __name__ == "__main__":
    run_smoke_test()
