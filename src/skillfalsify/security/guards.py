"""Input and artifact guards for untrusted trajectories and exports."""

from __future__ import annotations

import html
import ipaddress
import re
import socket
import zipfile
from pathlib import Path
from urllib.parse import urlparse


class ArchiveSafetyError(ValueError):
    pass


SECRET_PATTERNS = [
    re.compile(r"\b(?:sk|ghp|gho|xox[baprs])[-_A-Za-z0-9]{12,}\b"),
    re.compile(r"(?i)\b(api[_-]?key|password|secret|token)\s*[:=]\s*\S+"),
    re.compile(r"-----BEGIN [A-Z ]+PRIVATE KEY-----"),
]


def redact_secrets(text: str) -> str:
    redacted = text
    for pattern in SECRET_PATTERNS:
        redacted = pattern.sub("[REDACTED]", redacted)
    return redacted


def sanitize_display_text(text: str, max_characters: int = 20_000) -> str:
    bounded = text[:max_characters]
    without_controls = "".join(character for character in bounded if character >= " " or character in "\n\t")
    return html.escape(redact_secrets(without_controls), quote=True)


def resolve_scoped_path(base: Path, requested: str) -> Path:
    if "\x00" in requested:
        raise ValueError("path contains a null byte")
    base_resolved = base.resolve()
    candidate = (base_resolved / requested).resolve()
    if candidate != base_resolved and base_resolved not in candidate.parents:
        raise ValueError("path escapes the configured namespace")
    return candidate


def inspect_zip(path: Path, max_entries: int = 5_000, max_uncompressed: int = 512_000_000) -> list[str]:
    entries: list[str] = []
    total = 0
    with zipfile.ZipFile(path) as archive:
        if len(archive.infolist()) > max_entries:
            raise ArchiveSafetyError("archive contains too many entries")
        for info in archive.infolist():
            name = info.filename.replace("\\", "/")
            parts = [part for part in name.split("/") if part]
            if name.startswith("/") or re.match(r"^[A-Za-z]:", name) or ".." in parts:
                raise ArchiveSafetyError(f"unsafe archive path: {name}")
            unix_mode = (info.external_attr >> 16) & 0o170000
            if unix_mode == 0o120000:
                raise ArchiveSafetyError(f"symbolic links are not accepted: {name}")
            total += info.file_size
            if total > max_uncompressed:
                raise ArchiveSafetyError("archive exceeds the uncompressed size limit")
            entries.append(name)
    return entries


def validate_outbound_url(url: str, allow_local: bool = False) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("only absolute HTTP and HTTPS URLs are accepted")
    if parsed.username or parsed.password:
        raise ValueError("URL credentials are not accepted")
    addresses = {
        address[4][0]
        for address in socket.getaddrinfo(parsed.hostname, parsed.port or 443, type=socket.SOCK_STREAM)
    }
    for address in addresses:
        ip = ipaddress.ip_address(address)
        if not allow_local and (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
        ):
            raise ValueError("URL resolves to a blocked network range")
    return url
