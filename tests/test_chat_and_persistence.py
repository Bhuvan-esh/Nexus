import unittest
from fastapi.testclient import TestClient
from app.core.config import settings
settings.TESTING = True

from app.main import app
from app.db.database import db

class TestChatAndPersistence(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

        # Create a user to get auth token
        res = self.client.post("/api/v1/auth/signup", json={
            "email": "chatuser@nexus.ai",
            "password": "Password123!",
            "full_name": "Chat User"
        })
        if res.status_code == 201:
            self.token = res.json()["access_token"]
        else:
            # Login if already exists
            res_login = self.client.post("/api/v1/auth/login", json={
                "email": "chatuser@nexus.ai",
                "password": "Password123!"
            })
            self.token = res_login.json()["access_token"]
        self.headers = {"Authorization": f"Bearer {self.token}"}

    def test_chat_history_persistence(self):
        # 1. Save chat message
        msg_payload = {
            "input_text": "namaskara",
            "transliterated_text": "ನಮಸ್ಕಾರ",
            "confidence": 0.95,
            "confidence_tier": "high",
            "session_id": "sess_123"
        }
        res_post = self.client.post("/api/v1/history", json=msg_payload, headers=self.headers)
        self.assertEqual(res_post.status_code, 201)
        created_id = res_post.json()["id"]

        # 2. Retrieve chat history
        res_get = self.client.get("/api/v1/history", headers=self.headers)
        self.assertEqual(res_get.status_code, 200)
        history = res_get.json()
        self.assertGreaterEqual(len(history), 1)
        self.assertEqual(history[0]["input_text"], "namaskara")
        self.assertEqual(history[0]["transliterated_text"], "ನಮಸ್ಕಾರ")

        # 3. Clear chat history
        res_del = self.client.delete("/api/v1/history", headers=self.headers)
        self.assertEqual(res_del.status_code, 200)

        # 4. Verify empty
        res_after = self.client.get("/api/v1/history", headers=self.headers)
        self.assertEqual(len(res_after.json()), 0)

    def test_saved_phrases_crud(self):
        # 1. Save phrase
        phrase_payload = {
            "kannada_text": "ಹೇಗಿದ್ದೀರಾ",
            "english_text": "How are you",
            "category": "greetings"
        }
        res_post = self.client.post("/api/v1/phrases", json=phrase_payload, headers=self.headers)
        self.assertEqual(res_post.status_code, 201)
        phrase_id = res_post.json()["id"]

        # 2. Get saved phrases
        res_get = self.client.get("/api/v1/phrases", headers=self.headers)
        self.assertEqual(res_get.status_code, 200)
        phrases = res_get.json()
        self.assertGreaterEqual(len(phrases), 1)
        self.assertEqual(phrases[0]["id"], phrase_id)

        # 3. Delete saved phrase
        res_del = self.client.delete(f"/api/v1/phrases/{phrase_id}", headers=self.headers)
        self.assertEqual(res_del.status_code, 200)

    def test_user_settings_persistence(self):
        settings_payload = {
            "theme": "light",
            "keyboard_layout": "phonetic",
            "auto_transliterate": False
        }
        res_save = self.client.post("/api/v1/settings", json=settings_payload, headers=self.headers)
        self.assertEqual(res_save.status_code, 200)

        res_get = self.client.get("/api/v1/settings", headers=self.headers)
        self.assertEqual(res_get.status_code, 200)
        data = res_get.json()
        self.assertEqual(data["theme"], "light")
        self.assertEqual(data["keyboard_layout"], "phonetic")
        self.assertFalse(data["auto_transliterate"])

    def test_feedback_persisted_to_database(self):
        fb_payload = {
            "input_text": "mysuru",
            "predicted_text": "ಮೈಸುರು",
            "corrected_text": "ಮೈಸೂರು",
            "feedback_type": "manual_correction",
            "category_hint": "geography/districts"
        }
        res = self.client.post("/api/v1/feedback", json=fb_payload)
        self.assertEqual(res.status_code, 202)
        tracking_id = res.json()["tracking_id"]

        # Check database table directly
        import asyncio
        record = asyncio.run(db.fetch_one("SELECT * FROM feedback_quarantine WHERE tracking_id = ?", (tracking_id,)))
        self.assertIsNotNone(record)
        self.assertEqual(record["corrected_text"], "ಮೈಸೂರು")

if __name__ == "__main__":
    unittest.main()
