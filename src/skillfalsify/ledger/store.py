"""Append-only SQLite ledger with a verifiable event hash chain."""

from __future__ import annotations

import json
import sqlite3
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from skillfalsify.hashing import canonical_json, content_hash


@dataclass(frozen=True)
class LedgerEvent:
    sequence: int
    event_id: str
    namespace: str
    event_type: str
    payload: dict[str, Any]
    created_at: str
    previous_hash: str
    event_hash: str


class LedgerStore:
    """Stores immutable experiment events and rejects update or delete operations."""

    def __init__(self, path: Path | str = ":memory:") -> None:
        self.path = str(path)
        self._connection = sqlite3.connect(self.path, check_same_thread=False)
        self._connection.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        self._initialize()

    def _initialize(self) -> None:
        with self._connection:
            self._connection.executescript(
                """
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS events (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT NOT NULL UNIQUE,
                    namespace TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    previous_hash TEXT NOT NULL,
                    event_hash TEXT NOT NULL UNIQUE
                );
                CREATE TRIGGER IF NOT EXISTS events_no_update
                BEFORE UPDATE ON events
                BEGIN
                    SELECT RAISE(ABORT, 'ledger events are append only');
                END;
                CREATE TRIGGER IF NOT EXISTS events_no_delete
                BEFORE DELETE ON events
                BEGIN
                    SELECT RAISE(ABORT, 'ledger events are append only');
                END;
                """
            )

    def append(
        self,
        event_type: str,
        payload: dict[str, Any],
        namespace: str = "default",
    ) -> LedgerEvent:
        with self._lock:
            row = self._connection.execute(
                "SELECT event_hash FROM events ORDER BY sequence DESC LIMIT 1"
            ).fetchone()
            previous_hash = row["event_hash"] if row else "GENESIS"
            created_at = datetime.now(UTC).isoformat()
            identity_payload = {
                "namespace": namespace,
                "event_type": event_type,
                "payload": payload,
                "created_at": created_at,
                "previous_hash": previous_hash,
            }
            event_hash = content_hash(identity_payload)
            event_id = f"evt-{event_hash[:16]}"
            payload_json = canonical_json(payload)
            with self._connection:
                cursor = self._connection.execute(
                    """
                    INSERT INTO events (
                        event_id, namespace, event_type, payload_json,
                        created_at, previous_hash, event_hash
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        event_id,
                        namespace,
                        event_type,
                        payload_json,
                        created_at,
                        previous_hash,
                        event_hash,
                    ),
                )
            sequence = cursor.lastrowid
            if sequence is None:
                raise RuntimeError("ledger insert did not return a sequence")
            return LedgerEvent(
                sequence=sequence,
                event_id=event_id,
                namespace=namespace,
                event_type=event_type,
                payload=payload,
                created_at=created_at,
                previous_hash=previous_hash,
                event_hash=event_hash,
            )

    def list_events(self, namespace: str | None = None) -> list[LedgerEvent]:
        query = "SELECT * FROM events"
        params: tuple[str, ...] = ()
        if namespace is not None:
            query += " WHERE namespace = ?"
            params = (namespace,)
        query += " ORDER BY sequence"
        rows = self._connection.execute(query, params).fetchall()
        return [
            LedgerEvent(
                sequence=row["sequence"],
                event_id=row["event_id"],
                namespace=row["namespace"],
                event_type=row["event_type"],
                payload=json.loads(row["payload_json"]),
                created_at=row["created_at"],
                previous_hash=row["previous_hash"],
                event_hash=row["event_hash"],
            )
            for row in rows
        ]

    def verify_chain(self) -> tuple[bool, list[str]]:
        errors: list[str] = []
        previous_hash = "GENESIS"
        for event in self.list_events():
            expected = content_hash(
                {
                    "namespace": event.namespace,
                    "event_type": event.event_type,
                    "payload": event.payload,
                    "created_at": event.created_at,
                    "previous_hash": previous_hash,
                }
            )
            if event.previous_hash != previous_hash:
                errors.append(f"{event.event_id}: previous hash mismatch")
            if event.event_hash != expected:
                errors.append(f"{event.event_id}: event hash mismatch")
            previous_hash = event.event_hash
        return not errors, errors

    def close(self) -> None:
        self._connection.close()
