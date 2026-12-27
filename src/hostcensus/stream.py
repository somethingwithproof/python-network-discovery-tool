# SPDX-FileCopyrightText: 2026 Thomas Vincent <thomasvincent@gmail.com>
# SPDX-License-Identifier: MIT

"""JSON Lines results, written while a scan runs.

The first line describes the scan, each following line is one host, and the
last line is a summary. A file without a complete summary is a scan that
stopped early, however it stopped.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Iterator
from dataclasses import asdict
from typing import Any, TextIO

from hostcensus.models import Device, ServiceSpec
from hostcensus.output import scan_document
from hostcensus.scanner import HOST_DOWN

STREAM_FORMAT = "hostcensus-stream"
STREAM_VERSION = 1


class StreamWriter:
    """Writes one scan to an open text stream, one flushed line per record.

    Silent hosts are counted in the summary instead of written: a /8 has 16
    million addresses and most of them are unused.
    """

    def __init__(
        self,
        handle: TextIO,
        network: str,
        services: Iterable[ServiceSpec],
        *,
        timeout: float,
        backend: str,
        discover: bool = False,
    ) -> None:
        self._handle = handle
        self.hosts = self.responsive = self.hosts_with_errors = 0
        header = scan_document(
            STREAM_FORMAT,
            STREAM_VERSION,
            network,
            services,
            (),
            timeout=timeout,
            backend=backend,
            discover=discover,
        )
        # Both are known only at the end; the summary line carries them.
        del header["complete"], header["devices"]
        self._write({"type": "scan", **header})

    def _write(self, record: dict[str, Any]) -> None:
        self._handle.write(json.dumps(record, separators=(",", ":")) + "\n")
        self._handle.flush()

    def add(self, device: Device) -> None:
        self.hosts += 1
        silent = not device.alive and device.errors == [HOST_DOWN]
        if device.alive:
            self.responsive += 1
        elif device.errors and not silent:
            self.hosts_with_errors += 1
        if not silent:
            self._write({"type": "device", **asdict(device)})

    def finish(self, *, complete: bool) -> None:
        self._write(
            {
                "type": "summary",
                "complete": complete,
                "hosts": self.hosts,
                "responsive": self.responsive,
                "hosts_with_errors": self.hosts_with_errors,
            }
        )


def is_stream(text: str) -> bool:
    """Whether a file's first line is a scan stream header."""
    first, _, _ = text.partition("\n")
    try:
        header = json.loads(first)
    except json.JSONDecodeError:
        return False
    return isinstance(header, dict) and header.get("format") == STREAM_FORMAT


def stream_document(text: str) -> dict[str, Any]:
    """Rebuild the document form of a stream, as `scan -o report.json` would hold it.

    An unfinished last line and a missing summary are what a killed scan
    leaves behind, so they make the document incomplete, not unreadable.
    """
    lines = text.splitlines()
    records = _records(lines, truncated=not text.endswith("\n"))
    document: dict[str, Any] = {**next(records), "complete": False, "devices": []}
    summarised = False
    for record in records:
        if summarised:
            raise ValueError("records after the summary line")
        match record.pop("type", None):
            case "device":
                document["devices"].append(record)
            case "summary":
                _check_counts(document["devices"], record)
                document["complete"] = record["complete"]
                summarised = True
            case other:
                raise ValueError(f"unknown record type {other!r}")
    return document


def _check_counts(devices: list[dict[str, Any]], summary: dict[str, Any]) -> None:
    """Refuse a stream that lost lines: a missing host would look vanished."""
    responsive = sum(device.get("alive") is True for device in devices)
    failed = sum(
        device.get("alive") is not True and bool(device.get("errors")) for device in devices
    )
    if (responsive, failed) != (summary["responsive"], summary["hosts_with_errors"]):
        raise ValueError("the device lines do not match the summary's counts")


def _records(lines: list[str], *, truncated: bool) -> Iterator[dict[str, Any]]:
    summarised = False
    for number, line in enumerate(lines, 1):
        try:
            record = json.loads(line)
        except json.JSONDecodeError as e:
            if truncated and number == len(lines) and not summarised:
                return
            raise ValueError(f"line {number}: {e}") from e
        if not isinstance(record, dict):
            raise ValueError(f"line {number}: not an object")
        summarised = record.get("type") == "summary"
        yield record
