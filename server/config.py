"""Loads configuration from server/.env (git-ignored). No secrets live here."""

import os
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

FB_API_KEY = os.environ["FB_API_KEY"]
FB_DB_URL = os.environ["FB_DB_URL"]
FB_EMAIL = os.environ["FB_EMAIL"]
FB_PASSWORD = os.environ["FB_PASSWORD"]

NODE_ID = os.environ.get("NODE_ID", "HELMET-1")
ZONE_ID = os.environ.get("ZONE_ID", "gate-A")


def command_path(uid):
    return f"helmet/{uid}/nodes/{NODE_ID}/command"


def status_path(uid):
    return f"helmet/{uid}/nodes/{NODE_ID}/status"


def ack_path(uid):
    return f"helmet/{uid}/nodes/{NODE_ID}/ack"
