"""The HTTP API must not become open by accident."""

import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from agentweb.api import create_server
from agentweb.auth import Authenticator
from agentweb.errors import AuthenticationError
from agentweb.secrets import MappingSecretProvider


class AccessControlTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "keys.sqlite3"

    def authenticator(self, **secrets: str) -> Authenticator:
        return Authenticator(self.path, MappingSecretProvider(secrets))

    def test_open_only_before_the_first_key(self) -> None:
        authenticator = self.authenticator()
        self.assertFalse(authenticator.authenticate(None, "admin:*").authenticated)
        created = authenticator.key_store.create_key("org-a", ["admin:*"])
        authenticator.revoke_key("org-a", created["id"], "operator")
        for restarted in (authenticator, self.authenticator()):
            for header in (None, f"Bearer {created['secret']}"):
                with self.assertRaises(AuthenticationError):
                    restarted.authenticate(header, "search:read")

    def test_environment_key_restores_access(self) -> None:
        store = self.authenticator().key_store
        store.revoke_key("org-a", store.create_key("org-a", ["admin:*"])["id"], "operator")
        principal = self.authenticator(AGENTWEB_API_KEY="local").authenticate("Bearer local", "admin:*")
        self.assertTrue(principal.authenticated)

    def test_malformed_key_setting_is_refused(self) -> None:
        for value in ("{'key': ['search:read']}", '["key"]', '{"key": 5}', '{"key": {"scopes": null}}'):
            with self.subTest(value), self.assertRaisesRegex(ValueError, "AGENTWEB_API_KEYS") as caught:
                self.authenticator(AGENTWEB_API_KEYS=value)
            self.assertNotIn("search:read", str(caught.exception))

    def test_http_api_stays_closed_after_the_last_key_is_revoked(self) -> None:
        with patch.dict("os.environ", {"AGENTWEB_QUIET": "1"}):
            server = create_server("127.0.0.1", 0, self.path)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            base = f"http://127.0.0.1:{server.server_port}/v1"
            created = server.authenticator.key_store.create_key("org-a", ["admin:*"])
            header = {"Authorization": f"Bearer {created['secret']}"}
            urlopen(Request(f"{base}/admin/keys/{created['id']}", method="DELETE", headers=header)).close()
            for headers in ({}, header):
                with self.assertRaises(HTTPError) as caught:
                    urlopen(Request(f"{base}/observe", headers=headers))
                self.assertEqual(caught.exception.code, 401)
                self.assertIsNone(caught.exception.headers.get("Access-Control-Allow-Origin"))
                caught.exception.close()


if __name__ == "__main__":
    unittest.main()
