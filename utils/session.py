"""
utils/session.py
Simple in-memory + filesystem session manager per user.
"""

import os
import shutil

TEMP_DIR = "/tmp/gg_sessions"
os.makedirs(TEMP_DIR, exist_ok=True)

# In-memory store: { uid: { key: value } }
_store: dict = {}


class Session:

    @staticmethod
    def dir(uid: int) -> str:
        """Get (and create) the working directory for a user."""
        d = os.path.join(TEMP_DIR, str(uid))
        os.makedirs(d, exist_ok=True)
        return d

    @staticmethod
    def path(uid: int, filename: str) -> str:
        """Return full path for a file in the user's session dir."""
        return os.path.join(Session.dir(uid), filename)

    @staticmethod
    def set(uid: int, key: str, value):
        if uid not in _store:
            _store[uid] = {}
        _store[uid][key] = value

    @staticmethod
    def get(uid: int, key: str, default=None):
        return _store.get(uid, {}).get(key, default)

    @staticmethod
    def get_all(uid: int) -> dict:
        return _store.get(uid, {})

    @staticmethod
    def clear(uid: int):
        """Remove in-memory data and temp files for a user."""
        _store.pop(uid, None)
        user_dir = os.path.join(TEMP_DIR, str(uid))
        shutil.rmtree(user_dir, ignore_errors=True)
