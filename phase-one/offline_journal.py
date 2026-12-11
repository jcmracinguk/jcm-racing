"""Append-only local records for offline proposals and audit attempts."""

import json
import sqlite3
from contextlib import closing

from agent_controller import canonical
from offline_workflow import finalize
from publication_gate import digest


class OfflineJournal:
    def __init__(self, path):
        self.path = path
        with closing(self._connect()) as connection, connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS events (
                    sequence INTEGER PRIMARY KEY,
                    event_sha256 TEXT UNIQUE NOT NULL,
                    proposal_sha256 TEXT NOT NULL,
                    kind TEXT NOT NULL CHECK (kind IN ('proposal', 'audit')),
                    payload TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS events_proposal
                ON events (proposal_sha256, sequence)
            """)

    def _connect(self):
        return sqlite3.connect(self.path)

    def _append(self, proposal_sha256, kind, payload):
        content = canonical(payload)
        event_sha256 = digest({
            "proposal_sha256": proposal_sha256, "kind": kind, "payload": payload,
        })
        with closing(self._connect()) as connection, connection:
            connection.execute("""
                INSERT INTO events (event_sha256, proposal_sha256, kind, payload)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(event_sha256) DO NOTHING
            """, (event_sha256, proposal_sha256, kind, content))

    def save(self, proposal):
        proposal_sha256 = proposal["proposal_sha256"]
        if proposal_sha256 != digest({
            "record": proposal["record"], "challenge": proposal["challenge"],
        }):
            raise ValueError("Proposal hash mismatch")
        self._append(proposal_sha256, "proposal", proposal)
        return proposal_sha256

    def audit(self, proposal_sha256, approval, *, now, max_price_age_seconds):
        with closing(self._connect()) as connection:
            row = connection.execute("""
                SELECT payload FROM events
                WHERE proposal_sha256 = ? AND kind = 'proposal'
                ORDER BY sequence LIMIT 1
            """, (proposal_sha256,)).fetchone()
        if row is None:
            raise KeyError(proposal_sha256)
        findings = finalize(
            json.loads(row[0]), approval, now=now,
            max_price_age_seconds=max_price_age_seconds,
        )
        self._append(proposal_sha256, "audit", {
            "audited_at": now.isoformat(),
            "max_price_age_seconds": max_price_age_seconds,
            "approval": approval,
            "findings": findings,
        })
        return findings

    def history(self, proposal_sha256):
        with closing(self._connect()) as connection:
            rows = connection.execute("""
                SELECT kind, payload FROM events WHERE proposal_sha256 = ?
                ORDER BY sequence
            """, (proposal_sha256,)).fetchall()
        return [{"kind": kind, "payload": json.loads(payload)} for kind, payload in rows]
