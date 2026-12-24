"""Non-intrusive connectivity check: sign in and read the node's status.

Does NOT change the LED. Confirms the PC can authenticate and reach the same
helmet/<uid>/... subtree as the ESP32.
"""

import config
from firebase_rtdb import FirebaseRTDB


def main():
    fb = FirebaseRTDB(config.FB_API_KEY, config.FB_DB_URL, config.FB_EMAIL, config.FB_PASSWORD)
    print("signed in OK, uid:", fb.uid)
    print("status node:", fb.get(config.status_path(fb.uid)))


if __name__ == "__main__":
    main()
