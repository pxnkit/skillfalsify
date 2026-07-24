from __future__ import annotations

import sqlite3
import zipfile

import pytest

from skillfalsify.ledger.store import LedgerStore
from skillfalsify.security.guards import (
    ArchiveSafetyError,
    inspect_zip,
    redact_secrets,
    resolve_scoped_path,
    sanitize_display_text,
)


def test_ledger_chain_and_append_only_trigger(tmp_path):
    ledger = LedgerStore(tmp_path / "ledger.sqlite3")
    ledger.append("run.started", {"seed": 17})
    ledger.append("run.completed", {"success": True})
    valid, errors = ledger.verify_chain()
    assert valid
    assert not errors
    with pytest.raises(sqlite3.DatabaseError, match="append only"):
        ledger._connection.execute("UPDATE events SET event_type = 'tampered'")


def test_secret_redaction_and_display_sanitization():
    value = "api_key=super-secret-value <script>alert(1)</script>"
    assert "[REDACTED]" in redact_secrets(value)
    rendered = sanitize_display_text(value)
    assert "<script>" not in rendered
    assert "&lt;script&gt;" in rendered


def test_scoped_path_rejects_traversal(tmp_path):
    assert resolve_scoped_path(tmp_path, "safe/file.json").is_relative_to(tmp_path)
    with pytest.raises(ValueError, match="escapes"):
        resolve_scoped_path(tmp_path, "../outside.txt")


def test_archive_guard_rejects_traversal(tmp_path):
    archive_path = tmp_path / "unsafe.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("../escape.txt", "no")
    with pytest.raises(ArchiveSafetyError, match="unsafe archive path"):
        inspect_zip(archive_path)
