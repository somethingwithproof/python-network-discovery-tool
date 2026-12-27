# SPDX-FileCopyrightText: 2026 Thomas Vincent <thomasvincent@gmail.com>
# SPDX-License-Identifier: MIT

"""Service definitions: built-in defaults, TOML config and CLI selection."""

from __future__ import annotations

import math
import re
import tomllib
from collections.abc import Iterable
from dataclasses import replace
from pathlib import Path

from hostcensus.models import ServiceSpec
from hostcensus.probes import PROBES


class ConfigError(ValueError):
    """A service definition or selection is invalid."""


# A connect only needs a short wait. SNMP and TLS keep the scan-wide budget.
CONNECT_TIMEOUT = 0.3
_CONNECT_PROBES = frozenset({"tcp", "ssh", "mysql", "http", "smtp", "banner"})
_MIN_TIMEOUT = 0.05


def _spec(name: str, port: int, probe: str, timeout: float | None = None) -> ServiceSpec:
    budget = CONNECT_TIMEOUT if probe in _CONNECT_PROBES else None
    if timeout is not None:
        budget = timeout
    return ServiceSpec(name, port, PROBES[probe][1], probe, budget)


DEFAULT_SERVICES: tuple[ServiceSpec, ...] = (
    _spec("ssh", 22, "ssh"),
    _spec("snmp", 161, "snmp"),
    _spec("mysql", 3306, "mysql"),
    _spec("http", 80, "http"),
    _spec("https", 443, "https"),
)

# A service with one of these names was a plain connect check before the probe
# existed, and stays one unless the file asks for the probe.
EXPLICIT_PROBES = frozenset({"smtp", "banner"})

# Known by name to --services and --ports but left out of the default scan.
OPTIONAL_SERVICES: tuple[ServiceSpec, ...] = (
    _spec("smtp", 25, "smtp"),
    _spec("ftp", 21, "banner"),
    _spec("pop3", 110, "banner"),
    _spec("imap", 143, "banner"),
)

# Services one TOML file may define. --ports can add every TCP port on top;
# scanner.MAX_PROBES caps hosts times services.
MAX_SERVICES = 64

# What `--ports common` adds: ports that management, file, mail, database and
# web services register with IANA or use by long-standing default.
COMMON_PORTS = (
    21, 22, 23, 25, 53, 80, 88, 110, 111, 135, 139, 143, 389, 443, 445, 465, 514, 515,
    548, 554, 587, 631, 636, 873, 902, 993, 995, 1433, 1521, 1723, 1883, 2049, 2375,
    2376, 3000, 3128, 3260, 3268, 3306, 3389, 5000, 5060, 5432, 5601, 5672, 5900, 5985,
    5986, 6379, 6443, 8000, 8006, 8080, 8443, 8883, 9000, 9090, 9100, 9200, 9443, 10000,
    10250, 11211, 27017,
)  # fmt: skip

# Names end up in CSV cells and in exported shell scripts, so keep them plain.
_NAME = re.compile(r"[a-z][a-z0-9_-]{0,31}")


def _check_port(port: object, where: str) -> int:
    if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
        raise ConfigError(f"{where}: port must be an integer from 1 to 65535, got {port!r}")
    return port


def _check_name(name: str, where: str) -> str:
    if not _NAME.fullmatch(name):
        raise ConfigError(f"{where}: invalid service name {name!r}")
    return name


def _check_timeout(timeout: object, where: str) -> float:
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
        raise ConfigError(
            f"{where}: timeout must be at least {_MIN_TIMEOUT} seconds, got {timeout!r}"
        )
    if not math.isfinite(timeout) or timeout < _MIN_TIMEOUT:
        raise ConfigError(
            f"{where}: timeout must be at least {_MIN_TIMEOUT} seconds, got {timeout!r}"
        )
    return float(timeout)


def load_services(path: Path) -> tuple[ServiceSpec, ...]:
    """Merge the [services] table from a TOML file over the defaults.

    Example:
        [services.ssh-alt]
        port = 2222
        probe = "ssh"

    A service named like a built-in replaces it; `probe` defaults to the
    service name when that is a known probe, else "tcp". The probes in
    EXPLICIT_PROBES must be named.
    """
    try:
        document = tomllib.loads(path.read_text())
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
        raise ConfigError(f"cannot read config {path}: {e}") from e

    table = document.get("services", {})
    if not isinstance(table, dict):
        raise ConfigError(f"{path}: [services] must be a table")

    services = {s.name: s for s in DEFAULT_SERVICES}
    for name, entry in table.items():
        where = f"{path}: services.{name}"
        _check_name(name, where)
        if not isinstance(entry, dict):
            raise ConfigError(f"{where} must be a table")
        unknown = set(entry) - {"port", "probe", "timeout"}
        if unknown:
            raise ConfigError(f"{where}: unknown keys {sorted(unknown)}")
        probe = entry.get("probe", name if name in PROBES.keys() - EXPLICIT_PROBES else "tcp")
        if probe not in PROBES:
            raise ConfigError(f"{where}: unknown probe {probe!r} (known: {', '.join(PROBES)})")
        timeout = _check_timeout(entry["timeout"], where) if "timeout" in entry else None
        services[name] = _spec(name, _check_port(entry.get("port"), where), probe, timeout)
    if len(services) > MAX_SERVICES:
        raise ConfigError(f"{path}: {len(services)} services defined (max {MAX_SERVICES})")
    return tuple(services.values())


def select_services(
    services: tuple[ServiceSpec, ...],
    names: str | None,
    ports: str | None,
    *,
    banners: bool = False,
) -> tuple[ServiceSpec, ...]:
    """Apply --services (keep these names) and --ports (override or add ports).

    --ports takes a comma list of NAME=PORT, which moves a service, or a bare
    PORT or FIRST-LAST range, which adds plain TCP connect checks named
    tcp-PORT. "common" adds COMMON_PORTS. A range skips TCP ports a selected
    service already covers.
    """
    by_name = {s.name: s for s in services}
    if names:
        by_name = {s.name: s for s in OPTIONAL_SERVICES} | by_name
        wanted = [n.strip() for n in names.split(",") if n.strip()]
        missing = [n for n in wanted if n not in by_name]
        if missing:
            raise ConfigError(
                f"unknown service(s) {', '.join(missing)} (known: {', '.join(by_name)})"
            )
        by_name = {n: by_name[n] for n in wanted}

    apply_port_overrides(by_name, ports)
    if banners:
        by_name = {
            name: replace(spec, probe="banner") if spec.probe == "tcp" else spec
            for name, spec in by_name.items()
        }

    if not by_name:
        raise ConfigError("no services selected")
    selected = tuple(by_name.values())
    _reject_shared_endpoints(selected)
    return selected


def _reject_shared_endpoints(services: tuple[ServiceSpec, ...]) -> None:
    """History stores one state per port/protocol, so two probes cannot share one."""
    seen: dict[tuple[int, str], str] = {}
    for spec in services:
        key = (spec.port, spec.protocol)
        other = seen.get(key)
        if other is not None:
            raise ConfigError(f"{spec.name} and {other} both use {spec.port}/{spec.protocol}")
        seen[key] = spec.name


def apply_port_overrides(by_name: dict[str, ServiceSpec], ports: str | None) -> None:
    for item in (ports or "").split(","):
        item = item.strip()
        if not item:
            continue
        if item == "common":
            _add_ports(by_name, COMMON_PORTS)
            continue
        first, dash, last = item.partition("-")
        if dash and first.isdecimal() and last.isdecimal():
            low, high = (_check_port(int(end), "--ports") for end in (first, last))
            if low > high:
                raise ConfigError(f"--ports: {item!r} runs backwards")
            _add_ports(by_name, range(low, high + 1))
            continue
        name, sep, value = item.rpartition("=")
        if not value.isdigit():
            raise ConfigError(
                f"--ports: expected PORT, FIRST-LAST, common or NAME=PORT, got {item!r}"
            )
        port = _check_port(int(value), "--ports")
        if sep:
            if name not in by_name:
                raise ConfigError(f"--ports: unknown service {name!r}")
            spec = by_name[name]
            by_name[name] = ServiceSpec(spec.name, port, spec.protocol, spec.probe, spec.timeout)
        else:
            by_name[f"tcp-{port}"] = _spec(f"tcp-{port}", port, "tcp")


def _add_ports(by_name: dict[str, ServiceSpec], ports: Iterable[int]) -> None:
    """Add connect checks for the TCP ports that no selected service covers yet."""
    covered = {spec.port for spec in by_name.values() if spec.protocol == "tcp"}
    for port in ports:
        if port not in covered:
            name = f"tcp-{port}"
            if name in by_name:
                raise ConfigError(
                    f"--ports: service {name} already uses port {by_name[name].port}; rename it"
                )
            by_name[name] = _spec(name, port, "tcp")
