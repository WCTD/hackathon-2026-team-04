"""Multi-provider social authentication tests (Google, GitHub, Discord, Email/Password)."""

import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = str(PROJECT_ROOT / "backend")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

_TEMP = tempfile.TemporaryDirectory()
os.environ.setdefault("SCHOLARGO_DATABASE", os.path.join(_TEMP.name, "test_multiprovider.db"))
os.environ.setdefault("SCHOLARGO_SECRET_KEY", "test-only-multiprovider-secret-key")

import app as scholargo_app
from db import get_db_connection
import oauth_providers
from update_database import migrate


class MultiProviderAuthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scholargo_app.app.config.update(TESTING=True, SECRET_KEY="test-only-multiprovider-secret-key")

    def setUp(self):
        scholargo_app.rate_limiter.reset()
        migrate()
        conn = get_db_connection()
        try:
            for table in (
                "user_oauth_identities",
                "user_reminders",
                "account_assistant_history",
                "application_checklist",
                "application_tracker",
                "saved_scholarships",
                "assistant_profiles",
                "users",
            ):
                conn.execute(f"DELETE FROM {table}")
            conn.commit()
        finally:
            conn.close()
        self.client = scholargo_app.app.test_client()

    def tearDown(self):
        scholargo_app.rate_limiter.reset()

    def test_providers_endpoint_lists_only_three_oauth_providers_and_honors_placeholders(self):
        fake_env = {
            "GOOGLE_CLIENT_ID": "replace_with_your_google_client_id",
            "GOOGLE_CLIENT_SECRET": "replace_with_your_google_client_secret",
            "GITHUB_CLIENT_ID": "gh-live-client-id-999",
            "GITHUB_CLIENT_SECRET": "gh-live-secret-999",
            "DISCORD_CLIENT_ID": "",
            "DISCORD_CLIENT_SECRET": "",
        }
        with patch.dict(os.environ, fake_env, clear=False):
            resp = self.client.get("/api/auth/providers")
            self.assertEqual(resp.status_code, 200)
            body = resp.get_json()
            self.assertFalse(body["google_enabled"])
            self.assertTrue(body["email_password_enabled"])

            by_id = {p["id"]: p for p in body["providers"]}
            self.assertEqual(
                list(by_id.keys()),
                ["google", "github", "discord"],
            )
            self.assertFalse(by_id["google"]["enabled"])
            self.assertTrue(by_id["github"]["enabled"])
            self.assertTrue(by_id["github"]["supports_email"])
            self.assertTrue(by_id["google"]["supports_email"])
            self.assertTrue(by_id["discord"]["supports_email"])
            self.assertFalse(by_id["discord"]["enabled"])
            for removed in ("microsoft", "apple", "instagram"):
                self.assertNotIn(removed, by_id)

    def test_removed_providers_cannot_be_initiated_or_linked(self):
        stale_env = {
            "MICROSOFT_CLIENT_ID": "ms-client-123",
            "MICROSOFT_CLIENT_SECRET": "ms-secret-123",
            "APPLE_CLIENT_ID": "org.scholargo.web",
            "APPLE_TEAM_ID": "TEAM123456",
            "APPLE_KEY_ID": "KEY1234567",
            "APPLE_PRIVATE_KEY": "-----BEGIN PRIVATE KEY-----\nTESTKEYDATA\n-----END PRIVATE KEY-----",
            "INSTAGRAM_CLIENT_ID": "ig-client-123",
            "INSTAGRAM_CLIENT_SECRET": "ig-secret-123",
        }
        with patch.dict(os.environ, stale_env, clear=False):
            for removed in ("microsoft", "apple", "instagram"):
                self.assertIsNone(oauth_providers.normalize_provider_id(removed))
                self.assertIsNone(oauth_providers.get_provider_config(removed))
                self.assertFalse(oauth_providers.is_provider_configured(removed))
                with self.assertRaises(ValueError):
                    oauth_providers.build_provider_authorize_url(
                        removed, f"http://localhost:5000/api/auth/{removed}/callback", state="s1"
                    )

                start_resp = self.client.get(f"/api/auth/{removed}/start?format=json")
                self.assertEqual(start_resp.status_code, 404)

                cb_resp = self.client.get(f"/api/auth/{removed}/callback?state=s1&code=c1&format=json")
                self.assertEqual(cb_resp.status_code, 404)

                link_resp = self.client.post(f"/api/auth/{removed}/link", json={"password": "strong-password-999"})
                self.assertEqual(link_resp.status_code, 404)

            # Cross-site POST to removed Apple callback is rejected by CSRF protection
            apple_cross_post = self.client.post(
                "/api/auth/apple/callback?format=json",
                headers={"Origin": "https://appleid.apple.com", "Sec-Fetch-Site": "cross-site"},
                data={"state": "s1", "code": "c1"},
            )
            self.assertEqual(apple_cross_post.status_code, 403)

            # Even without cross-site headers, POST is no longer allowed on OAuth callbacks
            apple_same_post = self.client.post(
                "/api/auth/apple/callback?format=json",
                json={"state": "s1", "code": "c1"},
            )
            self.assertEqual(apple_same_post.status_code, 405)

            # Legacy email-less completion route is removed
            complete_resp = self.client.post(
                "/api/auth/oauth/complete-profile",
                json={"full_name": "Student", "email": "student@example.com"},
            )
            self.assertEqual(complete_resp.status_code, 404)

    def test_start_route_handles_unknown_and_unconfigured_providers(self):
        unknown = self.client.get("/api/auth/unknown_net/start?format=json")
        self.assertEqual(unknown.status_code, 404)

        with patch.dict(os.environ, {"DISCORD_CLIENT_ID": "", "DISCORD_CLIENT_SECRET": ""}, clear=False):
            unavail_json = self.client.get("/api/auth/discord/start?format=json")
            self.assertEqual(unavail_json.status_code, 503)
            self.assertFalse(unavail_json.get_json()["enabled"])

            unavail_redir = self.client.get("/api/auth/discord/start?origin=signup")
            self.assertEqual(unavail_redir.status_code, 302)
            self.assertIn("/pages/signup.html", unavail_redir.headers["Location"])
            self.assertIn("auth_error=discord_unavailable", unavail_redir.headers["Location"])

    def test_github_new_user_and_safe_next_redirect(self):
        env = {
            "GITHUB_CLIENT_ID": "gh-client-123",
            "GITHUB_CLIENT_SECRET": "gh-secret-123",
        }
        with patch.dict(os.environ, env, clear=False):
            start = self.client.get("/api/auth/github/start?next=https://evil.test/phish&format=json")
            self.assertEqual(start.status_code, 200)
            self.assertIn("github.com/login/oauth/authorize", start.get_json()["authorization_url"])

            with self.client.session_transaction() as sess:
                state_val = sess["oauth_github"]["state"]
                # Open redirect neutralized back to /pages/account.html
                self.assertEqual(sess["oauth_github"]["next"], "/pages/account.html")

            with patch.object(scholargo_app, "exchange_provider_code", return_value={"access_token": "gh-tok"}), \
                 patch.object(
                     scholargo_app,
                     "resolve_provider_identity",
                     return_value={
                         "sub": "gh-user-42",
                         "email": "ghstudent@example.com",
                         "email_verified": True,
                         "full_name": "GitHub Student",
                     },
                 ):
                cb = self.client.get(f"/api/auth/github/callback?state={state_val}&code=gh-code&format=json")
                self.assertEqual(cb.status_code, 201)
                user = cb.get_json()["user"]
                self.assertEqual(user["linked_providers"], ["github"])
                self.assertFalse(user["has_password"])

            me = self.client.get("/api/me")
            self.assertEqual(me.status_code, 200)
            self.assertEqual(me.get_json()["user"]["linked_providers"], ["github"])

            dash = self.client.get("/api/account/dashboard")
            self.assertEqual(dash.status_code, 200)
            self.assertEqual(dash.get_json()["user"]["linked_providers"], ["github"])

    def test_discord_and_github_password_verified_linking(self):
        # Register password account first
        self.client.post(
            "/api/register",
            json={"full_name": "Existing Scholar", "email": "scholar@uni.edu", "password": "strong-password-999"},
        )
        self.client.post("/api/logout")

        env = {
            "DISCORD_CLIENT_ID": "dc-client-123",
            "DISCORD_CLIENT_SECRET": "dc-secret-123",
            "GITHUB_CLIENT_ID": "gh-client-123",
            "GITHUB_CLIENT_SECRET": "gh-secret-123",
        }
        with patch.dict(os.environ, env, clear=False):
            self.client.get("/api/auth/discord/start?next=%2Fpages%2Fdiscover.html&format=json")
            with self.client.session_transaction() as sess:
                dc_state = sess["oauth_discord"]["state"]

            with patch.object(scholargo_app, "exchange_provider_code", return_value={"access_token": "dc-tok"}), \
                 patch.object(
                     scholargo_app,
                     "resolve_provider_identity",
                     return_value={
                         "sub": "dc-user-77",
                         "email": "scholar@uni.edu",
                         "email_verified": True,
                         "full_name": "Discord Scholar",
                     },
                 ):
                cb = self.client.get(f"/api/auth/discord/callback?state={dc_state}&code=dc-code&format=json")
                self.assertEqual(cb.status_code, 202)
                self.assertEqual(cb.get_json()["status"], "link_required")

            # Must remain logged out until password verified
            self.assertEqual(self.client.get("/api/me").status_code, 401)
            wrong = self.client.post("/api/auth/discord/link", json={"password": "wrong-password"})
            self.assertEqual(wrong.status_code, 401)

            right = self.client.post("/api/auth/discord/link", json={"password": "strong-password-999"})
            self.assertEqual(right.status_code, 200)
            self.assertEqual(right.get_json()["next"], "/pages/discover.html")
            self.assertIn("discord", right.get_json()["user"]["linked_providers"])

            # Signed-in user can link GitHub directly in mode=link
            self.client.get("/api/auth/github/start?mode=link&format=json")
            with self.client.session_transaction() as sess:
                gh_state = sess["oauth_github"]["state"]

            with patch.object(scholargo_app, "exchange_provider_code", return_value={"access_token": "gh-tok"}), \
                 patch.object(
                     scholargo_app,
                     "resolve_provider_identity",
                     return_value={
                         "sub": "gh-user-88",
                         "email": "altgithub@example.com",
                         "email_verified": True,
                         "full_name": "GitHub Scholar",
                     },
                 ):
                gh_cb = self.client.get(f"/api/auth/github/callback?state={gh_state}&code=gh-code&format=json")
                self.assertEqual(gh_cb.status_code, 200)
                self.assertEqual(sorted(gh_cb.get_json()["user"]["linked_providers"]), ["discord", "github"])

    def test_oauth_only_account_cannot_unlink_only_method_and_can_unlink_after_linking_second(self):
        env = {
            "DISCORD_CLIENT_ID": "dc-client-123",
            "DISCORD_CLIENT_SECRET": "dc-secret-123",
            "GITHUB_CLIENT_ID": "gh-client-123",
            "GITHUB_CLIENT_SECRET": "gh-secret-123",
        }
        with patch.dict(os.environ, env, clear=False):
            self.client.get("/api/auth/discord/start?format=json")
            with self.client.session_transaction() as sess:
                dc_state = sess["oauth_discord"]["state"]

            with patch.object(scholargo_app, "exchange_provider_code", return_value={"access_token": "dc-tok"}), \
                 patch.object(
                     scholargo_app,
                     "resolve_provider_identity",
                     return_value={
                         "sub": "dc-only-101",
                         "email": "discordonly@example.com",
                         "email_verified": True,
                         "full_name": "Discord Only Student",
                     },
                 ):
                cb = self.client.get(f"/api/auth/discord/callback?state={dc_state}&code=dc-code&format=json")
                self.assertEqual(cb.status_code, 201)
                self.assertEqual(cb.get_json()["user"]["linked_providers"], ["discord"])
                self.assertFalse(cb.get_json()["user"]["has_password"])

            # Cannot unlink the ONLY sign-in method (no password & 1 provider)
            blocked_unlink = self.client.delete("/api/auth/identities/discord")
            self.assertEqual(blocked_unlink.status_code, 400)

            # Link GitHub while signed in, then unlinking Discord succeeds
            self.client.get("/api/auth/github/start?mode=link&format=json")
            with self.client.session_transaction() as sess:
                gh_state = sess["oauth_github"]["state"]

            with patch.object(scholargo_app, "exchange_provider_code", return_value={"access_token": "gh-tok"}), \
                 patch.object(
                     scholargo_app,
                     "resolve_provider_identity",
                     return_value={
                         "sub": "gh-link-101",
                         "email": "discordonly@example.com",
                         "email_verified": True,
                         "full_name": "Discord Only GitHub",
                     },
                 ):
                link_cb = self.client.get(f"/api/auth/github/callback?state={gh_state}&code=gh-code&format=json")
                self.assertEqual(link_cb.status_code, 200)

            ok_unlink = self.client.delete("/api/auth/identities/discord")
            self.assertEqual(ok_unlink.status_code, 200)
            self.assertEqual(ok_unlink.get_json()["user"]["linked_providers"], ["github"])

    def test_unlink_guards_unauth_unknown_and_unlinked(self):
        self.assertEqual(self.client.delete("/api/auth/identities/google").status_code, 401)
        self.client.post(
            "/api/register",
            json={"full_name": "Pw User", "email": "pwuser@example.com", "password": "strong-password-123"},
        )
        for removed in ("microsoft", "apple", "instagram", "myspace"):
            self.assertEqual(self.client.delete(f"/api/auth/identities/{removed}").status_code, 404)
        self.assertEqual(self.client.delete("/api/auth/identities/github").status_code, 404)

    def test_frontend_auth_files_expose_only_allowed_providers(self):
        files_to_check = [
            PROJECT_ROOT / "frontend" / "js" / "auth.js",
            PROJECT_ROOT / "frontend" / "js" / "account.js",
            PROJECT_ROOT / "frontend" / "pages" / "login.html",
            PROJECT_ROOT / "frontend" / "pages" / "signup.html",
            PROJECT_ROOT / "frontend" / "pages" / "account.html",
        ]
        for fpath in files_to_check:
            text = fpath.read_text(encoding="utf-8").lower()
            for removed in ("microsoft", "apple", "instagram"):
                self.assertNotIn(removed, text, f"Found {removed} in {fpath.name}")

        auth_js = (PROJECT_ROOT / "frontend" / "js" / "auth.js").read_text(encoding="utf-8").lower()
        for kept in ("google", "github", "discord"):
            self.assertIn(kept, auth_js)


if __name__ == "__main__":
    unittest.main()
