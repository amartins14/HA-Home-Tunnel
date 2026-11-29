"""Per-request country enforcement for the connector.

Country rules are enforced here, at connection time, by looking up the visitor's address in the
offline DB-IP database. The connector denies a request from a blocked country instead of forwarding
it to Home Assistant, and never creates per-address block entries for it. The policy (which countries,
travel exceptions) is written by the service to a small file in the shared state folder; the database
is the same file the service downloads. Both live under /data/state, which this process already reads.
"""
import json
import os
import time
from pathlib import Path

import countrydb

STATE = Path(os.environ.get("HOME_TUNNEL_STATE", "/data/state"))
DB_FILE = Path(os.environ.get("HOME_TUNNEL_COUNTRY_DB", str(STATE / "dbip-country-lite.csv.gz")))
POLICY_FILE = Path(os.environ.get("HOME_TUNNEL_COUNTRY_POLICY", str(STATE / "country-policy.json")))
OFF = {"mode": "off", "codes": [], "travel": []}


def evaluate(policy, code, now):
    """Whether the country rule blocks callers from `code` right now (pure, for tests).

    `block` mode blocks the listed countries; `allow` mode blocks everything except the listed ones.
    A country in travel mode is let through until its time runs out."""
    if not isinstance(policy, dict) or policy.get("mode", "off") == "off" or not code:
        return False
    for item in policy.get("travel") or []:
        if isinstance(item, dict) and item.get("code") == code and (item.get("until") or 0) > now:
            return False
    listed = code in (policy.get("codes") or [])
    return listed if policy["mode"] == "block" else not listed


class CountryGuard:
    """Holds the current policy and database in memory. `reload_policy`/`reload_db` do the I/O (call
    them from a background task; `reload_db` parses ~40 MB, so run it in a thread). `denied` is a pure
    in-memory lookup safe to call in the request path."""

    def __init__(self, db_file=DB_FILE, policy_file=POLICY_FILE):
        self.db_file, self.policy_file = Path(db_file), Path(policy_file)
        self.policy = dict(OFF)
        self.policy_mtime = None
        self.db = None
        self.db_mtime = None

    @property
    def active(self):
        return self.policy.get("mode", "off") != "off"

    def reload_policy(self):
        """Cheap: re-read the policy file when it changes. Falls back to 'off' if missing or bad."""
        try:
            mtime = self.policy_file.stat().st_mtime
        except OSError:
            self.policy, self.policy_mtime = dict(OFF), None
            return
        if mtime == self.policy_mtime:
            return
        try:
            value = json.loads(self.policy_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.policy, self.policy_mtime = dict(OFF), None
            return
        self.policy = value if isinstance(value, dict) and value.get("mode") in ("off", "block", "allow") else dict(OFF)
        self.policy_mtime = mtime

    def reload_db(self):
        """Expensive: parse the database when the file changes, but only while a rule is active.
        Run this in a thread. Releases the database from memory when no rule is active."""
        if not self.active:
            self.db, self.db_mtime = None, None
            return
        try:
            mtime = self.db_file.stat().st_mtime
        except OSError:
            self.db, self.db_mtime = None, None
            return
        if self.db is not None and mtime == self.db_mtime:
            return
        try:
            self.db = countrydb.CountryDB.parse(self.db_file.read_bytes())
            self.db_mtime = mtime
        except (OSError, ValueError):
            self.db, self.db_mtime = None, None

    def denied(self, ip, now=None):
        """The two-letter country code to deny this address for, or None to let it through. Pure and
        in-memory: unknown country, no database or no active rule all mean 'allow'."""
        if not self.active or self.db is None or not ip:
            return None
        code = self.db.country(ip)
        if not code:
            return None
        return code if evaluate(self.policy, code, time.time() if now is None else now) else None
