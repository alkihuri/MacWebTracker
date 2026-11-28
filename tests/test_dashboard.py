"""Tests for dashboard authentication gating and basic route behavior."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from core.config import load_config
from core.storage import Storage
from dashboard.app import create_app
from dashboard.auth import (
    is_dashboard_configured,
    set_dashboard_password,
    verify_dashboard_password,
)


class DashboardAuthTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.storage = Storage(Path(self.temp_dir.name) / "tracker.db")

    def test_not_configured_until_password_is_set(self) -> None:
        self.assertFalse(is_dashboard_configured(self.storage))
        set_dashboard_password(self.storage, "correct horse battery staple")
        self.assertTrue(is_dashboard_configured(self.storage))

    def test_verify_rejects_wrong_password(self) -> None:
        set_dashboard_password(self.storage, "correct horse battery staple")
        self.assertTrue(
            verify_dashboard_password(self.storage, "correct horse battery staple")
        )
        self.assertFalse(verify_dashboard_password(self.storage, "wrong"))

    def test_empty_password_rejected(self) -> None:
        with self.assertRaises(ValueError):
            set_dashboard_password(self.storage, "")


class DashboardRouteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.storage = Storage(Path(self.temp_dir.name) / "tracker.db")
        app_config = load_config("config.yaml")
        self.app = create_app(app_config, storage=self.storage)
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

    def test_unauthenticated_requests_are_redirected_to_login(self) -> None:
        for path in ("/", "/devices", "/domains", "/analytics"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 302)
            self.assertIn("/login", response.headers["Location"])

    def test_login_requires_configured_password(self) -> None:
        response = self.client.get("/login")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"No dashboard password is configured", response.data)

    def test_login_then_access_dashboard(self) -> None:
        set_dashboard_password(self.storage, "correct horse battery staple")
        response = self.client.post(
            "/login",
            data={"password": "correct horse battery staple"},
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Overview", response.data)

        response = self.client.get("/devices")
        self.assertEqual(response.status_code, 200)

    def test_wrong_password_denies_access(self) -> None:
        set_dashboard_password(self.storage, "correct horse battery staple")
        self.client.post("/login", data={"password": "wrong"})
        response = self.client.get("/")
        self.assertEqual(response.status_code, 302)


if __name__ == "__main__":
    unittest.main()
