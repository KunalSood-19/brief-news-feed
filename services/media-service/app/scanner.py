"""ClamAV INSTREAM client.

ClamAV is optional. When `CLAMAV_HOST` is configured, uploads are scanned
before any decoding or re-encoding. With `CLAMAV_FAIL_CLOSED=true` (the
default) an unreachable scanner rejects the upload instead of guessing.
"""
from __future__ import annotations

import socket
import struct

from brief_common.errors import AppError
from brief_common.logging import get_logger

from .config import Settings

logger = get_logger("brief.media.scanner")

_CHUNK = 8192


class VirusScanner:
    def __init__(
        self,
        host: str | None,
        port: int,
        timeout: float,
        fail_closed: bool,
    ) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout
        self.fail_closed = fail_closed

    @property
    def enabled(self) -> bool:
        return bool(self.host)

    def scan(self, data: bytes) -> None:
        if not self.enabled:
            return
        try:
            with socket.create_connection((self.host, self.port), timeout=self.timeout) as sock:
                sock.sendall(b"zINSTREAM\0")
                for offset in range(0, len(data), _CHUNK):
                    chunk = data[offset : offset + _CHUNK]
                    sock.sendall(struct.pack("!I", len(chunk)))
                    sock.sendall(chunk)
                sock.sendall(struct.pack("!I", 0))

                response = bytearray()
                while not response.endswith(b"\0"):
                    piece = sock.recv(4096)
                    if not piece:
                        break
                    response.extend(piece)
        except OSError as exc:
            logger.error("virus_scan_unavailable", extra={"host": self.host}, exc_info=exc)
            if self.fail_closed:
                raise AppError(
                    "SCAN_UNAVAILABLE",
                    "Uploads cannot be accepted right now. Please retry.",
                    503,
                ) from exc
            logger.warning("virus_scan_skipped")
            return

        result = response.decode("utf-8", errors="replace").strip("\0 \r\n")
        if result.endswith("OK"):
            return
        if "FOUND" in result:
            logger.warning("virus_scan_found", extra={"result": result[:200]})
            raise AppError("MALWARE_DETECTED", "This file cannot be uploaded.", 422)
        logger.error("virus_scan_unexpected", extra={"result": result[:200]})
        if self.fail_closed:
            raise AppError(
                "SCAN_UNAVAILABLE",
                "Uploads cannot be accepted right now. Please retry.",
                503,
            )


def build_scanner(settings: Settings) -> VirusScanner:
    return VirusScanner(
        host=settings.clamav_host,
        port=settings.clamav_port,
        timeout=settings.clamav_timeout_seconds,
        fail_closed=settings.clamav_fail_closed,
    )
