import unittest
from fastapi.testclient import TestClient
from app.core.config import settings
settings.TESTING = True

from app.main import app

class TestAuthEndpoints(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_signup_login_profile_flow(self):
        # 1. Signup
        signup_payload = {
            "email": "testuser@nexus.ai",
            "password": "Password123!",
            "full_name": "Nexus Tester"
        }
        res = self.client.post("/api/v1/auth/signup", json=signup_payload)
        self.assertEqual(res.status_code, 201)
        data = res.json()
        self.assertIn("access_token", data)
        self.assertEqual(data["user"]["email"], "testuser@nexus.ai")
        self.assertEqual(data["user"]["full_name"], "Nexus Tester")
        self.assertFalse(data["user"]["is_verified"])
        token = data["access_token"]

        # 2. Duplicate signup should be rejected
        res_dup = self.client.post("/api/v1/auth/signup", json=signup_payload)
        self.assertEqual(res_dup.status_code, 400)

        # 3. Login with correct password
        login_payload = {
            "email": "testuser@nexus.ai",
            "password": "Password123!"
        }
        res_login = self.client.post("/api/v1/auth/login", json=login_payload)
        self.assertEqual(res_login.status_code, 200)
        login_data = res_login.json()
        self.assertIn("access_token", login_data)

        # 4. Login with incorrect password
        res_fail = self.client.post("/api/v1/auth/login", json={"email": "testuser@nexus.ai", "password": "wrong"})
        self.assertEqual(res_fail.status_code, 401)

        # 5. Get current profile with Bearer token
        headers = {"Authorization": f"Bearer {token}"}
        res_me = self.client.get("/api/v1/auth/me", headers=headers)
        self.assertEqual(res_me.status_code, 200)
        self.assertEqual(res_me.json()["email"], "testuser@nexus.ai")

        # 6. Unauthorized access without token
        res_unauth = self.client.get("/api/v1/auth/me")
        self.assertEqual(res_unauth.status_code, 401)

        # 7. Update profile
        res_update = self.client.put(
            "/api/v1/auth/me",
            json={"full_name": "Updated Name", "avatar_url": "https://avatar.url/pic.png"},
            headers=headers
        )
        self.assertEqual(res_update.status_code, 200)
        self.assertEqual(res_update.json()["full_name"], "Updated Name")
        self.assertEqual(res_update.json()["avatar_url"], "https://avatar.url/pic.png")

    def test_google_login_auto_provision(self):
        google_payload = {
            "email": "googleuser@gmail.com",
            "name": "Google User",
            "avatar_url": "https://google.com/avatar.jpg"
        }
        res = self.client.post("/api/v1/auth/google", json=google_payload)
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertIn("access_token", data)
        self.assertEqual(data["user"]["email"], "googleuser@gmail.com")
        self.assertTrue(data["user"]["is_verified"])

if __name__ == "__main__":
    unittest.main()
