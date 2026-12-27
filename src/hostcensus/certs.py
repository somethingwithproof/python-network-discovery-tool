# SPDX-FileCopyrightText: 2026 Thomas Vincent <thomasvincent@gmail.com>
# SPDX-License-Identifier: MIT

"""Certificates that need attention, read from a saved scan without any traffic."""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from rich.console import Console
from rich.markup import escape
from rich.table import Table

from hostcensus.probes import clean
from hostcensus.scan_settings import UNKNOWN, host_sort_key
from hostcensus.targets import stored_target

CERTS_FORMAT = "hostcensus-certs"
CERTS_VERSION = 1

_WINDOW = re.compile(r"(\d{1,5})d")
# Shown first to last: the most urgent problem a certificate has.
EXPIRED, EXPIRING, SELF_SIGNED, UNVERIFIED = "expired", "expiring", "self-signed", "unverified"


@dataclass(slots=True)
class Finding:
    """One HTTPS service whose certificate needs attention."""

    ip: str
    hostname: str
    port: int
    problem: str
    # ISO 8601, or "" when the scan could not verify the certificate: details
    # of a certificate that failed verification are never recorded.
    not_after: str = ""
    subject: str = ""
    reason: str = ""


@dataclass(slots=True)
class CertReport:
    source: str
    checked_at: str
    within_days: int
    # HTTPS services whose certificate was read or refused.
    checked: int = 0
    findings: list[Finding] = field(default_factory=list)
    # HTTPS services the scan could not observe, or that completed no handshake.
    unconfirmed: list[Finding] = field(default_factory=list)

    @property
    def clear(self) -> bool:
        return not self.findings and not self.unconfirmed

    def to_dict(self) -> dict[str, Any]:
        return {"format": CERTS_FORMAT, "version": CERTS_VERSION, **asdict(self)}


def parse_window(text: str) -> int:
    """Days in a window such as 30d."""
    match = _WINDOW.fullmatch(text)
    if match is None:
        raise ValueError(f"expected a number of days such as 30d, got {text!r}")
    return int(match[1])


def _text(details: dict[str, Any], key: str) -> str:
    return clean(str(details.get(key) or ""))


def _judge(details: dict[str, Any], now: datetime, limit: datetime) -> tuple[str, str]:
    """The most urgent problem and its reason, or two empty strings."""
    if details.get("cert_verified") is not True:
        reason = _text(details, "cert_verify_error")
        return (EXPIRED if "expired" in reason else UNVERIFIED), reason
    expiry = datetime.fromisoformat(str(details["cert_not_after"]))
    if expiry.tzinfo is None:
        raise ValueError("cert_not_after has no time zone")
    if expiry <= now:
        return EXPIRED, ""
    if expiry <= limit:
        return EXPIRING, ""
    return (SELF_SIGNED, "") if details.get("cert_self_signed") is True else ("", "")


def check_certificates(
    devices: Iterable[Any],
    source: str,
    within_days: int,
    *,
    https_ports: Collection[int] = (443,),
    now: datetime | None = None,
) -> CertReport:
    """Sort every HTTPS observation into healthy, needing attention or unconfirmed.

    Raises ValueError for stored data no scan produces; files are untrusted.
    """
    now = now or datetime.now(UTC)
    limit = now + timedelta(days=within_days)
    report = CertReport(source, now.isoformat(timespec="seconds"), within_days)
    for device in devices:
        if not isinstance(device, dict):
            raise ValueError("device entry is not an object")
        ip = stored_target(device.get("ip"))
        hostname = clean(str(device.get("hostname", "")))
        for service in device.get("services") or ():
            _check_service(report, ip, hostname, service, https_ports, now, limit)
    if not https_ports and not report.checked and not report.unconfirmed:
        raise ValueError(f"{source}: the scan did not check HTTPS")
    report.findings.sort(key=lambda f: (f.not_after or "0", host_sort_key(f.ip), f.port))
    report.unconfirmed.sort(key=lambda f: (host_sort_key(f.ip), f.port))
    return report


def _check_service(
    report: CertReport,
    ip: str,
    hostname: str,
    service: Any,
    https_ports: Collection[int],
    now: datetime,
    limit: datetime,
) -> None:
    if not isinstance(service, dict) or not isinstance(service.get("details", {}), dict):
        raise ValueError(f"{ip}: malformed service entry")
    details, port = service.get("details", {}), service.get("port")
    observed = "cert_verified" in details or "tls_error" in details
    # A failed probe left no details; only what the scan planned marks it.
    if not observed and not (service.get("state") == UNKNOWN and port in https_ports):
        return
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError(f"{ip}: invalid port {port!r}")
    if "cert_verified" not in details or (
        details["cert_verified"] is True and "cert_not_after" not in details
    ):
        reason = _text(details, "tls_error") or _text(details, "cert_error") or "probe failed"
        report.unconfirmed.append(Finding(ip, hostname, port, "unconfirmed", reason=reason))
        return
    report.checked += 1
    problem, reason = _judge(details, now, limit)
    if problem:
        report.findings.append(
            Finding(
                ip,
                hostname,
                port,
                problem,
                _text(details, "cert_not_after"),
                _text(details, "cert_subject"),
                reason,
            )
        )


def print_certificates(report: CertReport, console: Console) -> None:
    if report.clear and not report.checked:
        console.print("[yellow]No HTTPS certificates in this scan[/yellow]")
        return
    if report.clear:
        console.print(
            f"[green]{report.checked} certificates checked, none need attention "
            f"within {report.within_days} days[/green]"
        )
        return
    table = Table(title=f"Certificates needing attention within {report.within_days} days")
    for heading in ("Problem", "Host", "Port", "Expires", "Subject or reason"):
        table.add_column(heading)
    for entry in (*report.findings, *report.unconfirmed):
        colour = "red" if entry.problem in (EXPIRED, UNVERIFIED) else "yellow"
        table.add_row(
            f"[{colour}]{entry.problem}[/{colour}]",
            escape(f"{entry.ip} {entry.hostname}".rstrip()),
            str(entry.port),
            escape(entry.not_after.partition("T")[0]) or "-",
            escape(entry.reason or entry.subject),
        )
    console.print(table)
