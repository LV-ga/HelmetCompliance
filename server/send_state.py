"""Manually push an awareness state from the PC to the ESP32.

    python send_state.py alert      # red
    python send_state.py warn       # yellow
    python send_state.py ok         # green
    python send_state.py off        # all off

Proves the PC -> cloud -> ESP32 path before the detector drives it.
"""

import sys
import time

import config
from firebase_rtdb import FirebaseRTDB

VALID = ("ok", "warn", "alert", "off")


def main():
    state = sys.argv[1] if len(sys.argv) > 1 else "alert"
    if state not in VALID:
        print(f"usage: python send_state.py [{'|'.join(VALID)}]")
        sys.exit(1)

    fb = FirebaseRTDB(config.FB_API_KEY, config.FB_DB_URL, config.FB_EMAIL, config.FB_PASSWORD)
    print("signed in, uid:", fb.uid)

    cmd_id = f"pc-{int(time.time())}"
    fb.put(config.command_path(fb.uid), {"state": state, "cmd_id": cmd_id})
    print(f"wrote command: state={state} cmd_id={cmd_id}")

    time.sleep(2)  # give the ESP32 a moment to apply + ACK
    print("ack node:", fb.get(config.ack_path(fb.uid)))


if __name__ == "__main__":
    main()
