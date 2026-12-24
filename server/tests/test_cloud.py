"""Integration test: Firebase auth + RTDB write/read round-trip.

Writes to a '_selftest' node the ESP32 does NOT subscribe to, so running this
never changes the physical LED. Skipped automatically with no network or no
.env credentials.

Run:  ./.venv/bin/python -m unittest tests.test_cloud
"""

import os
import socket
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def online(host="identitytoolkit.googleapis.com"):
    try:
        socket.create_connection((host, 443), timeout=5).close()
        return True
    except OSError:
        return False


@unittest.skipUnless(os.path.exists(os.path.join(ROOT, ".env")), ".env not present")
@unittest.skipUnless(online(), "no network")
class TestCloudRoundTrip(unittest.TestCase):
    def test_auth_and_write_read(self):
        import config
        from firebase_rtdb import FirebaseRTDB

        fb = FirebaseRTDB(config.FB_API_KEY, config.FB_DB_URL,
                          config.FB_EMAIL, config.FB_PASSWORD)
        self.assertTrue(fb.uid, "sign-in returned no uid")

        # non-intrusive path (not the real 'command' node) -> LED unaffected
        path = f"helmet/{fb.uid}/nodes/{config.NODE_ID}/_selftest"
        token = f"test-{int(time.time())}"
        fb.put(path, {"state": "warn", "cmd_id": token})

        got = fb.get(path)
        self.assertEqual(got.get("cmd_id"), token)
        self.assertEqual(got.get("state"), "warn")


if __name__ == "__main__":
    unittest.main()
