# SPDX-FileCopyrightText: 2026 Thomas Vincent <thomasvincent@gmail.com>
# SPDX-License-Identifier: MIT

"""Typer command-line interface."""

from __future__ import annotations

# Python 3.15 defers these imports until first use (PEP 810); older versions
# ignore the name and import them here. It keeps `--help` and `--version` quick.
__lazy_modules__ = [
    "hostcensus.export",
    "rich.progress",
    "sqlite3",
]

import asyncio
import inspect
import json
import logging
import sqlite3
import sys
from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any, Literal, cast, get_type_hints

import typer
from rich import print as rprint
from rich.console import Console
from rich.logging import RichHandler
from rich.progress import BarColumn, Progress, SpinnerColumn, TaskProgressColumn, TextColumn

from hostcensus.certs import check_certificates, parse_window, print_certificates
from hostcensus.compat import (
    DEFAULT_HISTORY,
    DEFAULT_PROFILE_CONFIG,
    LEGACY_HISTORY,
    LEGACY_PROFILE_CONFIG,
    default_path,
    get_env,
    promote_legacy_env,
)
from hostcensus.config import DEFAULT_SERVICES, ConfigError, load_services, select_services
from hostcensus.diff import (
    Inventory,
    SnapshotError,
    compare,
    https_ports,
    load_inventory,
    print_diff,
    write_snapshot,
)
from hostcensus.export import ExportError, KadupulOptions, kadupul_script, write_script
from hostcensus.history import HistoryStore, compare_scans, utc_now
from hostcensus.i18n import set_locale, t
from hostcensus.models import Device, ServiceSpec
from hostcensus.output import (
    console,
    open_text,
    print_results,
    report_json,
    save_csv,
    save_json,
    write_text,
)
from hostcensus.preflight import PreflightResult, check_plan, paths_overlap
from hostcensus.probes import SnmpCredentials
from hostcensus.profiles import load_profiles, resolve_profile
from hostcensus.scan_settings import HOSTCENSUS_VERSION
from hostcensus.scanner import (
    DEFAULT_CONCURRENCY,
    DEFAULT_DEADLINE,
    DEFAULT_TIMEOUT,
    HOST_DOWN,
    MAX_CONCURRENCY,
    MAX_DEADLINE,
    MAX_RETRIES,
    BackendUnavailableError,
    NetworkScanner,
    ScanDeadlineError,
)
from hostcensus.stream import StreamWriter
from hostcensus.targets import MAX_HOSTS, MAX_STREAM_HOSTS, read_targets

logger = logging.getLogger(__name__)

# Mirrors probes.AUTH_PROTOCOLS / PRIV_PROTOCOLS; Typer needs the literal types.
AuthProtocol = Literal["MD5", "SHA", "SHA224", "SHA256", "SHA384", "SHA512"]
PrivProtocol = Literal["DES", "AES", "AES128", "AES192", "AES192C", "AES256", "AES256C"]

# Typer app for modern CLI
app = typer.Typer(
    name="hostcensus",
    help="🔍 Network scanner for SSH, SNMP, MySQL, HTTP and HTTPS discovery",
    # Locals of scan() include SNMP secrets; never print them in a traceback.
    pretty_exceptions_show_locals=False,
    add_completion=False,
)


def configure_logging(level: int = logging.INFO) -> None:
    """Send hostcensus's log records to stderr, keeping stdout for results.

    Configured per invocation rather than at import, so importing hostcensus as
    a library leaves the caller's logging alone.
    """
    package = logging.getLogger("hostcensus")
    package.handlers = [
        RichHandler(console=Console(stderr=True), rich_tracebacks=True, show_time=False)
    ]
    package.setLevel(level)


def _print_version(requested: bool) -> None:
    if requested:
        typer.echo(f"hostcensus {HOSTCENSUS_VERSION}")
        raise typer.Exit()


@app.callback()
def main(
    _version: bool = typer.Option(
        False,
        "--version",
        callback=_print_version,
        is_eager=True,
        help="Show the version and exit.",
    ),
    lang: str | None = typer.Option(
        None,
        "--lang",
        help="Language code for CLI messages (overrides LC_ALL/LC_MESSAGES/LANG)",
    ),
) -> None:
    """Network service inventory for networks you administer."""
    set_locale(lang)
    promote_legacy_env()
    configure_logging()


def explicit_option(ctx: typer.Context, name: str) -> bool:
    source = ctx.get_parameter_source(name)
    return source is not None and source.name == "COMMANDLINE"


@dataclass(slots=True)
class ScanOptions:
    """One typed schema shared by the CLI parser and scan orchestration."""

    network: list[str] | None = field(
        default=None,
        metadata={
            "cli": typer.Argument(
                None, help="CIDR networks (e.g., 192.168.1.0/24) or IPs, or one hostname"
            )
        },
    )
    targets_file: Path | None = field(
        default=None,
        metadata={
            "cli": typer.Option(
                None, "--targets-file", help="File of networks and IPs, one per line; # comments"
            )
        },
    )
    output: Path | None = field(
        default=None,
        metadata={
            "cli": typer.Option(
                None, "--output", "-o", help="Output file (JSON or CSV, detected by extension)"
            )
        },
    )
    output_format: Literal["json", "jsonl", "csv", "kadupul", "auto"] = field(
        default="auto",
        metadata={
            "cli": typer.Option(
                "auto",
                "--format",
                "-f",
                help="Output format (auto-detects from filename; .sh means kadupul; json and jsonl without -o go to stdout)",
            )
        },
    )
    verbose: bool = field(
        default=False,
        metadata={"cli": typer.Option(False, "--verbose", "-v", help="Enable verbose logging")},
    )
    quiet: bool = field(
        default=False,
        metadata={
            "cli": typer.Option(
                False, "--quiet", "-q", help="Suppress table output and informational logs"
            )
        },
    )
    backend: Literal["asyncio", "nmap"] = field(
        default="asyncio",
        metadata={
            "cli": typer.Option(
                "asyncio",
                "--backend",
                help="Host discovery: asyncio probes only, or an nmap ping sweep first",
            )
        },
    )
    timeout: float = field(
        default=DEFAULT_TIMEOUT,
        metadata={
            "cli": typer.Option(
                DEFAULT_TIMEOUT, "--timeout", min=0.05, help="Seconds to wait for each probe"
            )
        },
    )
    concurrency: int = field(
        default=DEFAULT_CONCURRENCY,
        metadata={
            "cli": typer.Option(
                DEFAULT_CONCURRENCY,
                "--concurrency",
                min=1,
                max=MAX_CONCURRENCY,
                help="Maximum probes in flight",
            )
        },
    )
    deadline: float = field(
        default=DEFAULT_DEADLINE,
        metadata={
            "cli": typer.Option(
                DEFAULT_DEADLINE,
                "--deadline",
                min=1,
                max=MAX_DEADLINE,
                envvar="HOSTCENSUS_DEADLINE",
                help="Stop the whole scan after this many seconds and exit 4 with a partial report",
            )
        },
    )
    config: Path | None = field(
        default=None,
        metadata={
            "cli": typer.Option(
                None, "--config", help="TOML file whose [services] table extends the defaults"
            )
        },
    )
    services: str | None = field(
        default=None,
        metadata={
            "cli": typer.Option(
                None, "--services", help="Comma list of service names to check (default: all)"
            )
        },
    )
    ports: str | None = field(
        default=None,
        metadata={
            "cli": typer.Option(
                None,
                "--ports",
                help="Comma list of NAME=PORT overrides, extra TCP PORTs, FIRST-LAST ranges or `common`",
            )
        },
    )
    banners: bool = field(
        default=False,
        metadata={
            "cli": typer.Option(
                False,
                "--banners/--no-banners",
                help="Read what services on plain TCP ports say first, to identify them",
            )
        },
    )
    # Read from HOSTCENSUS_SNMP_COMMUNITY only. The option stays defined, hidden, so a value
    # given on the command line is refused with a pointer to the replacement.
    snmp_community: str | None = field(
        default=None,
        metadata={
            "cli": typer.Option(
                None,
                "--snmp-community",
                envvar="HOSTCENSUS_SNMP_COMMUNITY",
                hidden=True,
                show_default=False,
            )
        },
    )
    snmp_community_file: Path | None = field(
        default=None,
        metadata={
            "cli": typer.Option(
                None,
                "--snmp-community-file",
                envvar="HOSTCENSUS_SNMP_COMMUNITY_FILE",
                help="File holding the SNMPv2c community (or set HOSTCENSUS_SNMP_COMMUNITY)",
                show_default=False,
            )
        },
    )
    snmp_user: str | None = field(
        default=None,
        metadata={
            "cli": typer.Option(
                None, "--snmp-user", envvar="HOSTCENSUS_SNMP_USER", help="SNMPv3 user name"
            )
        },
    )
    snmp_auth_protocol: AuthProtocol = field(
        default="SHA",
        metadata={
            "cli": typer.Option(
                "SHA", "--snmp-auth-protocol", envvar="HOSTCENSUS_SNMP_AUTH_PROTOCOL"
            )
        },
    )
    # Read from HOSTCENSUS_SNMP_AUTH_KEY only. The option stays defined, hidden, so a value
    # given on the command line is refused with a pointer to the replacement.
    snmp_auth_key: str | None = field(
        default=None,
        metadata={
            "cli": typer.Option(
                None,
                "--snmp-auth-key",
                envvar="HOSTCENSUS_SNMP_AUTH_KEY",
                hidden=True,
                show_default=False,
            )
        },
    )
    snmp_auth_key_file: Path | None = field(
        default=None,
        metadata={
            "cli": typer.Option(
                None,
                "--snmp-auth-key-file",
                envvar="HOSTCENSUS_SNMP_AUTH_KEY_FILE",
                help="File holding the SNMPv3 authentication passphrase (or set HOSTCENSUS_SNMP_AUTH_KEY)",
                show_default=False,
            )
        },
    )
    snmp_priv_protocol: PrivProtocol = field(
        default="AES",
        metadata={
            "cli": typer.Option(
                "AES", "--snmp-priv-protocol", envvar="HOSTCENSUS_SNMP_PRIV_PROTOCOL"
            )
        },
    )
    # Read from HOSTCENSUS_SNMP_PRIV_KEY only. The option stays defined, hidden, so a value
    # given on the command line is refused with a pointer to the replacement.
    snmp_priv_key: str | None = field(
        default=None,
        metadata={
            "cli": typer.Option(
                None,
                "--snmp-priv-key",
                envvar="HOSTCENSUS_SNMP_PRIV_KEY",
                hidden=True,
                show_default=False,
            )
        },
    )
    snmp_priv_key_file: Path | None = field(
        default=None,
        metadata={
            "cli": typer.Option(
                None,
                "--snmp-priv-key-file",
                envvar="HOSTCENSUS_SNMP_PRIV_KEY_FILE",
                help="File holding the SNMPv3 privacy passphrase (or set HOSTCENSUS_SNMP_PRIV_KEY)",
                show_default=False,
            )
        },
    )
    save_snapshot: Path | None = field(
        default=None,
        metadata={
            "cli": typer.Option(
                None,
                "--save-snapshot",
                help="Also write a versioned snapshot for `hostcensus diff`",
            )
        },
    )
    profile: str | None = field(
        default=None,
        metadata={"cli": typer.Option(None, "--profile", help="Named inventory profile")},
    )
    exclude: list[str] | None = field(
        default=None,
        metadata={
            "cli": typer.Option(None, "--exclude", help="Excluded IP/CIDR; repeat as needed")
        },
    )
    max_hosts: int = field(
        default=MAX_HOSTS,
        metadata={
            "cli": typer.Option(
                MAX_HOSTS,
                "--max-hosts",
                min=1,
                max=MAX_STREAM_HOSTS,
                help=f"Largest network to accept; above {MAX_HOSTS} needs --format jsonl",
            )
        },
    )
    discover: bool = field(
        default=False,
        metadata={
            "cli": typer.Option(
                False,
                "--discover/--no-discover",
                help="Probe only hosts that answer a quick connect to common ports",
            )
        },
    )
    retries: int = field(
        default=0,
        metadata={
            "cli": typer.Option(
                0, "--retries", min=0, max=MAX_RETRIES, help="Repeat probes that get no answer"
            )
        },
    )
    max_rate: float | None = field(
        default=None,
        metadata={
            "cli": typer.Option(
                None,
                "--max-rate",
                min=0.1,
                help="Most probes to start per second (default: no limit)",
            )
        },
    )
    reverse_dns: bool = field(
        default=True,
        metadata={
            "cli": typer.Option(
                True, "--dns/--no-dns", help="Look up the DNS name of each host that answers"
            )
        },
    )
    history: Path | None = field(
        default=None,
        metadata={"cli": typer.Option(None, "--history", help="Opt-in SQLite scan history")},
    )
    tls_ca_file: Path | None = field(
        default=None,
        metadata={
            "cli": typer.Option(
                None,
                "--tls-ca-file",
                envvar="HOSTCENSUS_TLS_CA_FILE",
                help="PEM bundle to verify HTTPS certificates against instead of the system store",
            )
        },
    )


def scan_options(command: Callable[..., None]) -> Callable[..., None]:
    """Expose the option schema as a concrete signature for Typer introspection."""
    hints = get_type_hints(ScanOptions)
    parameters = [
        inspect.Parameter("ctx", inspect.Parameter.POSITIONAL_OR_KEYWORD, annotation=typer.Context)
    ]
    parameters.extend(
        inspect.Parameter(
            entry.name,
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
            annotation=hints[entry.name],
            default=entry.metadata["cli"],
        )
        for entry in fields(ScanOptions)
    )
    cast(Any, command).__signature__ = inspect.Signature(parameters)
    return command


@dataclass(slots=True)
class ScanPlan:
    network: str
    backend: Literal["asyncio", "nmap"]
    timeout: float
    concurrency: int
    max_hosts: int
    services: tuple[ServiceSpec, ...]
    exclusions: list[str]
    max_rate: float | None = None
    reverse_dns: bool = True
    discover: bool = False
    retries: int = 0
    stream: bool = False


@app.command()
@scan_options
def scan(ctx: typer.Context, **values: Any) -> None:
    """Scan services, record inventory, and export observations on an administered network."""
    options = ScanOptions(**values)
    if options.verbose:
        configure_logging(logging.DEBUG)
    elif options.quiet:
        configure_logging(logging.WARNING)
    snmp = scan_credentials(ctx, options)
    plan = scan_plan(ctx, options)
    store = scan_preflight(options, plan)
    if plan.stream:
        stream_scan(options, plan, snmp)
        return
    started_at = utc_now()
    devices, complete = scan_devices(options, plan, snmp)
    if not complete:
        # A partial scan would make the hosts it never reached look vanished
        # to diff and history, so only the report records it.
        typer.echo(
            t(
                "cli.scan_incomplete",
                deadline=f"{options.deadline:g}",
                count=len(devices),
            ),
            err=True,
        )
    elif store is not None:
        record_history(store, options, plan, devices, started_at)
    report_scan(options, plan, devices, complete=complete)
    if not complete:
        raise typer.Exit(EXIT_INCOMPLETE)


SECRET_OPTIONS = ("snmp_community", "snmp_auth_key", "snmp_priv_key")
MAX_SECRET_BYTES = 4096


def read_secret_file(path: Path, flag: str) -> str:
    """Return a secret file's text without one trailing newline.

    Errors name the file but never include any of its contents.
    """
    try:
        with path.open("rb") as handle:
            data = handle.read(MAX_SECRET_BYTES + 1)
    except OSError as exc:
        raise ValueError(
            t("cli.secret_cannot_read", flag=flag, path=path, error=exc.strerror or exc)
        ) from exc
    if len(data) > MAX_SECRET_BYTES:
        raise ValueError(t("cli.secret_too_large", flag=flag, path=path, limit=MAX_SECRET_BYTES))
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(t("cli.secret_not_utf8", flag=flag, path=path)) from exc
    text = text.removesuffix("\n").removesuffix("\r")
    if not text:
        raise ValueError(t("cli.secret_empty", flag=flag, path=path))
    return text


def load_secrets(ctx: typer.Context, options: ScanOptions) -> None:
    """Fill secret options from their files, refusing command-line values."""
    for name in SECRET_OPTIONS:
        flag = "--" + name.replace("_", "-")
        env = f"HOSTCENSUS_{name.upper()}"
        if explicit_option(ctx, name):
            raise ValueError(t("cli.secret_cli_refused", flag=flag, env=env))
        path = getattr(options, f"{name}_file")
        if path is None:
            continue
        if getattr(options, name) is not None:
            raise ValueError(t("cli.secret_both_set", env=env, flag=flag))
        setattr(options, name, read_secret_file(path, f"{flag}-file"))


def scan_credentials(ctx: typer.Context, options: ScanOptions) -> SnmpCredentials | None:
    try:
        load_secrets(ctx, options)
    except ValueError as exc:
        typer.echo(t("cli.error_prefix", error=exc), err=True)
        raise typer.Exit(2) from exc
    if not any(
        (options.snmp_community, options.snmp_user, options.snmp_auth_key, options.snmp_priv_key)
    ):
        return None
    try:
        return SnmpCredentials(
            community=options.snmp_community,
            user=options.snmp_user,
            auth_protocol=options.snmp_auth_protocol,
            auth_key=options.snmp_auth_key,
            priv_protocol=options.snmp_priv_protocol,
            priv_key=options.snmp_priv_key,
        )
    except ValueError as exc:
        typer.echo(t("cli.error_prefix", error=exc), err=True)
        raise typer.Exit(2) from exc


# Exit status when --deadline stopped the scan; a partial report was written.
EXIT_INCOMPLETE = 4

# Options whose CLI value overrides a profile only when given explicitly;
# otherwise the profile's value wins over the option's default.
PROFILE_OVERRIDES = (
    "backend",
    "timeout",
    "concurrency",
    "max_hosts",
    "max_rate",
    "reverse_dns",
    "discover",
    "retries",
    "banners",
)


def scan_plan(ctx: typer.Context, options: ScanOptions) -> ScanPlan:
    return build_plan(options, {n for n in PROFILE_OVERRIDES if explicit_option(ctx, n)})


def requested_network(options: ScanOptions) -> str | None:
    """Targets from the command line and --targets-file as one comma-separated list."""
    targets = list(options.network or ())
    if options.targets_file is not None:
        try:
            targets += read_targets(options.targets_file)
        except (OSError, UnicodeDecodeError) as exc:
            raise ValueError(f"cannot read {options.targets_file}: {exc}") from exc
    return ", ".join(targets) or None


def build_plan(options: ScanOptions, explicit: set[str]) -> ScanPlan:
    """Resolve options and an optional profile into one validated plan.

    scan and preflight both use this, so preflight checks what scan would run.
    """
    if options.profile is not None and options.config is None:
        options.config = default_path(
            DEFAULT_PROFILE_CONFIG, DEFAULT_PROFILE_CONFIG, LEGACY_PROFILE_CONFIG
        )
    overrides = {
        name: getattr(options, name) if name in explicit else None for name in PROFILE_OVERRIDES
    }
    overrides.update(services=options.services, ports=options.ports, exclusions=options.exclude)
    try:
        settings = resolve_profile(
            requested_network(options), options.config, options.profile, overrides
        )
        services = select_services(
            load_services(options.config) if options.config else DEFAULT_SERVICES,
            settings.get("services", options.services),
            settings.get("ports", options.ports),
            banners=settings.get("banners", options.banners),
        )
        return ScanPlan(
            network=str(settings["network"]),
            backend=settings.get("backend", options.backend),
            timeout=settings.get("timeout", options.timeout),
            concurrency=settings.get("concurrency", options.concurrency),
            max_hosts=settings.get("max_hosts", options.max_hosts),
            services=services,
            exclusions=settings.get("exclusions", []),
            max_rate=settings.get("max_rate", options.max_rate),
            reverse_dns=settings.get("reverse_dns", options.reverse_dns),
            discover=settings.get("discover", options.discover),
            retries=settings.get("retries", options.retries),
            stream=streams(options),
        )
    except ValueError as exc:
        typer.echo(t("cli.error_prefix", error=exc), err=True)
        raise typer.Exit(2) from exc


def plan_checks(options: ScanOptions, plan: ScanPlan) -> PreflightResult:
    """Run the no-traffic checks for a plan, exiting 2 on invalid input."""
    try:
        return check_plan(
            plan.network,
            plan.services,
            plan.backend,
            plan.max_hosts,
            plan.exclusions,
            [
                path
                for path in (options.output, options.save_snapshot, options.history)
                if path is not None
            ],
            config=options.config,
            history=options.history,
            tls_ca_file=options.tls_ca_file,
            concurrency=plan.concurrency,
            stream=plan.stream,
        )
    except ValueError as exc:
        typer.echo(t("cli.error_prefix", error=exc), err=True)
        raise typer.Exit(2) from exc


def scan_preflight(options: ScanOptions, plan: ScanPlan) -> HistoryStore | None:
    result = plan_checks(options, plan)
    failed = [check for check in result["checks"] if check["status"] == "error"]
    if failed:
        for check in failed:
            typer.echo(
                t("cli.preflight_failed", check=check["check"], detail=check["detail"]),
                err=True,
            )
        raise typer.Exit(1)
    store = HistoryStore(options.history) if options.history is not None else None
    if store is not None:
        try:
            store.initialize()
        except (OSError, ValueError, sqlite3.Error) as exc:
            typer.echo(t("cli.history_failed", error=exc), err=True)
            raise typer.Exit(1) from exc
    return store


def make_scanner(
    options: ScanOptions, plan: ScanPlan, snmp: SnmpCredentials | None
) -> NetworkScanner:
    try:
        return NetworkScanner(
            backend=plan.backend,
            timeout=plan.timeout,
            concurrency=plan.concurrency,
            services=plan.services,
            snmp=snmp,
            tls_ca_file=str(options.tls_ca_file) if options.tls_ca_file else None,
            max_hosts=plan.max_hosts,
            exclusions=plan.exclusions,
            deadline=options.deadline,
            max_rate=plan.max_rate,
            reverse_dns=plan.reverse_dns,
            discover=plan.discover,
            retries=plan.retries,
        )
    except (ValueError, BackendUnavailableError) as exc:
        typer.echo(t("cli.error_prefix", error=exc), err=True)
        raise typer.Exit(1 if isinstance(exc, BackendUnavailableError) else 2) from exc


def scan_progress(quiet: bool) -> Progress:
    return Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        # Progress is diagnostics, like the logs: stdout carries only the
        # report, so `--format json` without -o stays one JSON document.
        console=Console(stderr=True),
        disable=quiet,
    )


def scan_devices(
    options: ScanOptions, plan: ScanPlan, snmp: SnmpCredentials | None
) -> tuple[list[Device], bool]:
    """Run the scan; the flag is False when --deadline cut it short."""
    scanner = make_scanner(options, plan, snmp)
    with scan_progress(options.quiet) as progress:
        try:
            return asyncio.run(scanner.scan_network(plan.network, progress)), True
        except ScanDeadlineError as exc:
            return exc.devices, False
        except (ValueError, BackendUnavailableError) as exc:
            typer.echo(t("cli.error_prefix", error=exc), err=True)
            raise typer.Exit(1 if isinstance(exc, BackendUnavailableError) else 2) from exc


def streams(options: ScanOptions) -> bool:
    """Whether results are written as they arrive: --format jsonl or a .jsonl file."""
    if options.output_format != "auto":
        return options.output_format == "jsonl"
    return options.output is not None and options.output.suffix.lower() in (".jsonl", ".ndjson")


def stream_scan(options: ScanOptions, plan: ScanPlan, snmp: SnmpCredentials | None) -> None:
    """Scan and write each host as it finishes, so memory stays flat on large networks."""
    scanner = make_scanner(options, plan, snmp)
    complete = True
    try:
        with (
            nullcontext(sys.stdout) if options.output is None else open_text(options.output)
        ) as handle:
            writer = StreamWriter(
                handle,
                plan.network,
                plan.services,
                timeout=plan.timeout,
                backend=plan.backend,
                discover=plan.discover,
            )
            with scan_progress(options.quiet) as progress:
                try:
                    asyncio.run(scanner.stream_network(plan.network, writer.add, progress))
                except ScanDeadlineError:
                    complete = False
            writer.finish(complete=complete)
    except (ValueError, BackendUnavailableError) as exc:
        typer.echo(t("cli.error_prefix", error=exc), err=True)
        raise typer.Exit(1 if isinstance(exc, BackendUnavailableError) else 2) from exc
    except OSError as exc:
        typer.echo(t("cli.cannot_write", path=options.output or "stdout", error=exc), err=True)
        raise typer.Exit(1) from exc
    if not complete:
        typer.echo(
            t("cli.scan_incomplete", deadline=f"{options.deadline:g}", count=writer.hosts), err=True
        )
        raise typer.Exit(EXIT_INCOMPLETE)
    if not options.quiet:
        typer.echo(
            f"{writer.hosts} hosts scanned, {writer.responsive} responded, "
            f"{writer.hosts_with_errors} could not be observed",
            err=True,
        )


def _port_states(device: Device) -> dict[str, str]:
    states: dict[str, str] = {}
    for service in device.services:
        key = f"{service.port}/{service.protocol}"
        if key in states:
            raise ValueError(f"{device.ip}: more than one observation for {key}")
        states[key] = service.state
    return states


def observation_status(device: Device) -> str:
    if device.alive:
        return "up"
    if device.errors == [HOST_DOWN]:
        return "unresponsive"
    return "error" if device.errors else "unknown"


def record_history(
    store: HistoryStore,
    options: ScanOptions,
    plan: ScanPlan,
    devices: list[Device],
    started_at: str,
) -> None:
    observations = []
    for device in devices:
        record = asdict(device)
        record["status"] = observation_status(device)
        record["port_states"] = _port_states(device)
        observations.append(record)
    metadata = {
        "schema_version": 1,
        "hostcensus_version": HOSTCENSUS_VERSION,
        "profile": options.profile,
        "target": plan.network,
        "backend": plan.backend,
        "timeout": plan.timeout,
        "concurrency": plan.concurrency,
        "max_hosts": plan.max_hosts,
        "max_rate": plan.max_rate,
        "reverse_dns": plan.reverse_dns,
        "discover": plan.discover,
        "retries": plan.retries,
        "exclusions": plan.exclusions,
        "services": [asdict(spec) for spec in plan.services],
        "ports": sorted({f"{spec.port}/{spec.protocol}" for spec in plan.services}),
    }
    try:
        scan_id = store.save(metadata, observations, started_at)
    except (OSError, ValueError, sqlite3.Error) as exc:
        typer.echo(t("cli.history_failed", error=exc), err=True)
        raise typer.Exit(1) from exc
    if not options.quiet:
        typer.echo(t("cli.saved_history_scan", scan_id=scan_id))


def report_scan(
    options: ScanOptions, plan: ScanPlan, devices: list[Device], *, complete: bool = True
) -> None:
    context = {**_report_context(plan), "complete": complete}
    if options.output is None and options.output_format == "json":
        # The report replaces the table so stdout stays one JSON document.
        typer.echo(report_json(devices, **context), nl=False)
    elif options.output_format != "auto" and options.output is None:
        logger.warning(t("cli.format_needs_output", format=options.output_format))
    elif not options.quiet:
        print_results(devices)
    if options.output:
        save_report(options, plan, devices, context)
    if options.save_snapshot and complete:
        try:
            write_snapshot(
                options.save_snapshot,
                plan.network,
                plan.services,
                devices,
                timeout=plan.timeout,
                backend=plan.backend,
                discover=plan.discover,
            )
        except OSError as exc:
            typer.echo(t("cli.cannot_write", path=options.save_snapshot, error=exc), err=True)
            raise typer.Exit(1) from exc


def _report_context(plan: ScanPlan) -> dict[str, Any]:
    return {
        "network": plan.network,
        "services": plan.services,
        "timeout": plan.timeout,
        "backend": plan.backend,
        "discover": plan.discover,
    }


def report_format(output: Path, selected: str) -> str:
    if selected != "auto":
        return selected
    extension = output.suffix.lower()
    formats = {".json": "json", ".csv": "csv", ".sh": "kadupul"}
    if extension not in formats:
        logger.warning(t("cli.unknown_extension", extension=extension))
    return formats.get(extension, "json")


def save_report(
    options: ScanOptions, plan: ScanPlan, devices: list[Device], context: dict[str, Any]
) -> None:
    if options.output is None:
        return
    try:
        match report_format(options.output, options.output_format):
            case "json":
                save_json(devices, options.output, **context)
            case "csv":
                save_csv(devices, options.output)
            case "kadupul":
                opts = KadupulOptions(
                    snmp_user=options.snmp_user,
                    auth_protocol=options.snmp_auth_protocol,
                    priv_protocol=options.snmp_priv_protocol,
                )
                script = kadupul_script(
                    (asdict(device) for device in devices), opts, f"scan {plan.network}"
                )
                write_script(options.output, script, secret=False)
    except ExportError as exc:
        typer.echo(t("cli.error_prefix", error=exc), err=True)
        raise typer.Exit(2) from exc
    except OSError as exc:
        typer.echo(t("cli.cannot_write", path=options.output, error=exc), err=True)
        raise typer.Exit(1) from exc


@app.command()
def export(
    source: Path = typer.Argument(..., help="Snapshot or scan -o JSON report"),
    output: Path = typer.Option(..., "--output", "-o", help="Script to write"),
    template: int = typer.Option(
        0,
        "--template",
        min=0,
        help="Kadupul host template id (see add_device.php --list-host-templates)",
    ),
    snmp_user: str | None = typer.Option(None, "--snmp-user", envvar="HOSTCENSUS_SNMP_USER"),
    snmp_auth_protocol: AuthProtocol = typer.Option(
        "SHA", "--snmp-auth-protocol", envvar="HOSTCENSUS_SNMP_AUTH_PROTOCOL"
    ),
    snmp_priv_protocol: PrivProtocol = typer.Option(
        "AES", "--snmp-priv-protocol", envvar="HOSTCENSUS_SNMP_PRIV_PROTOCOL"
    ),
    include_credentials: bool = typer.Option(
        False,
        "--include-credentials",
        help="Write SNMP secrets from HOSTCENSUS_SNMP_* into the script instead of env references",
    ),
    allow_partial: bool = typer.Option(
        False,
        "--allow-partial",
        help="Export a report from a scan stopped by --deadline; unreached hosts are left out",
    ),
) -> None:
    """
    Write a Kadupul import script: one `php cli/add_device.php` call per host.

    Run the result on the Kadupul server: KADUPUL_ROOT=/path sh SCRIPT
    """
    try:
        inventory = load_inventory(source, allow_partial=allow_partial)
        warn_partial([inventory])
        opts = KadupulOptions(
            template=template,
            snmp_user=snmp_user,
            auth_protocol=snmp_auth_protocol,
            priv_protocol=snmp_priv_protocol,
            # Secrets only ever come from the environment here, never argv.
            community=get_env("SNMP_COMMUNITY") if include_credentials else None,
            auth_key=get_env("SNMP_AUTH_KEY") if include_credentials else None,
            priv_key=get_env("SNMP_PRIV_KEY") if include_credentials else None,
            include_credentials=include_credentials,
        )
        script = kadupul_script(inventory.devices, opts, str(source), complete=inventory.complete)
    except (SnapshotError, ExportError) as e:
        typer.echo(t("cli.error_prefix", error=e), err=True)
        raise typer.Exit(2) from e
    if include_credentials:
        logger.warning(t("cli.credentials_warning", output=output))
    try:
        write_script(output, script, secret=include_credentials)
    except OSError as e:
        typer.echo(t("cli.cannot_write", path=output, error=e), err=True)
        raise typer.Exit(1) from e


def warn_partial(inventories: list[Inventory]) -> None:
    """Say on stderr which inputs --allow-partial let through."""
    for inventory in inventories:
        if not inventory.complete:
            logger.warning(t("cli.partial_warning", label=inventory.label))


# Distinct from 1 (error) and 2 (usage), so scripts can branch on "changed".
EXIT_CHANGED = 3


@app.command()
def diff(
    old: Path = typer.Argument(..., help="Earlier snapshot (or scan -o JSON report)"),
    new: Path = typer.Argument(..., help="Later snapshot (or scan -o JSON report)"),
    format: Literal["table", "json"] = typer.Option("table", "--format", "-f"),
    output: Path | None = typer.Option(
        None, "--output", "-o", help="Also write the diff as JSON here"
    ),
    allow_partial: bool = typer.Option(
        False,
        "--allow-partial",
        help="Compare a report from a scan stopped by --deadline; its unreached hosts are unscanned",
    ),
) -> None:
    """
    Compare two snapshots: new and vanished hosts, opened and closed ports,
    changed service versions.

    Exit status: 0 no changes, 3 changes or unconfirmed observations, 2 unreadable
    or incomplete input, 1 write error.
    """
    try:
        inventories = [load_inventory(path, allow_partial=allow_partial) for path in (old, new)]
    except SnapshotError as e:
        typer.echo(t("cli.error_prefix", error=e), err=True)
        raise typer.Exit(2) from e
    warn_partial(inventories)
    result = compare(*inventories)

    if format == "json":
        text = json.dumps(result.to_dict(), indent=2) + "\n"
        if output is None:
            typer.echo(text, nl=False)
    else:
        print_diff(result, console)
    if output is not None:
        try:
            write_text(output, json.dumps(result.to_dict(), indent=2) + "\n")
        except OSError as e:
            typer.echo(t("cli.cannot_write", path=output, error=e), err=True)
            raise typer.Exit(1) from e
    raise typer.Exit(EXIT_CHANGED if result.changed else 0)


@app.command(name="history")
def history_command(
    history_path: Path = typer.Option(DEFAULT_HISTORY, "--history"),
    limit: int = typer.Option(20, min=1, max=1000),
) -> None:
    """List saved inventory IDs and summaries, newest first; never creates a database."""
    history_path = default_path(history_path, DEFAULT_HISTORY, LEGACY_HISTORY)
    try:
        summaries = HistoryStore(history_path).list_summaries(limit)
        listing = {"format": "hostcensus-history", "version": 1, "scans": summaries}
        typer.echo(json.dumps(listing, indent=2))
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as exc:
        typer.echo(t("cli.history_failed", error=exc), err=True)
        raise typer.Exit(1) from exc


@app.command(name="compare")
def history_compare(
    before: int = typer.Argument(..., min=1, help="Earlier scan ID"),
    after: int = typer.Argument(..., min=1, help="Later scan ID"),
    history_path: Path = typer.Option(DEFAULT_HISTORY, "--history"),
    output: Path | None = typer.Option(None, "--output", "-o", help="Write comparison JSON"),
) -> None:
    """Compare equal-scope snapshots without scanning or claiming failed hosts disappeared."""
    history_path = default_path(history_path, DEFAULT_HISTORY, LEGACY_HISTORY)
    try:
        store = HistoryStore(history_path)
        report = compare_scans(store.get(before), store.get(after))
        rendered = json.dumps(report, indent=2)
        if output is not None:
            if paths_overlap(output, history_path):
                raise ValueError(t("cli.comparison_overwrite_history"))
            from hostcensus.history import check_writable_path

            check_writable_path(output)
            write_text(output, rendered + "\n")
        else:
            typer.echo(rendered)
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as exc:
        typer.echo(t("cli.comparison_failed", error=exc), err=True)
        raise typer.Exit(1) from exc


@app.command()
def certs(
    source: Path | None = typer.Argument(None, help="Snapshot, or a json or jsonl scan report"),
    history_path: Path | None = typer.Option(
        None, "--history", help="Read a scan from this history database instead of a file"
    ),
    scan_id: int | None = typer.Option(
        None, "--scan", min=1, help="Scan ID in --history (default: the latest)"
    ),
    within: str = typer.Option("30d", "--within", help="Report certificates expiring this soon"),
    format: Literal["table", "json"] = typer.Option("table", "--format", "-f"),
    allow_partial: bool = typer.Option(
        False, "--allow-partial", help="Read a scan that stopped early; unreached hosts are missing"
    ),
) -> None:
    """
    List certificates that expire soon, have expired or failed verification.

    Reads a saved scan and sends no traffic. Exit status: 0 none need attention,
    3 findings or HTTPS services that could not be observed, 2 unreadable input.
    """
    try:
        days = parse_window(within)
        if (source is None) == (history_path is None):
            raise ValueError("give either a report file or --history")
        if history_path is not None:
            store = HistoryStore(history_path)
            if scan_id is None:
                latest = store.list_summaries(1)
                if not latest:
                    raise ValueError(f"{history_path} holds no scans")
                scan_id = latest[0]["id"]
            scan = store.get(scan_id)
            devices, label = scan["devices"], f"{history_path} scan {scan_id}"
            ports = https_ports(scan["metadata"]["services"])
        elif source is not None:
            if scan_id is not None:
                raise ValueError("--scan needs --history")
            inventory = load_inventory(source, allow_partial=allow_partial)
            warn_partial([inventory])
            devices, label = [*inventory.devices, *inventory.uncertain_devices], str(source)
            ports = inventory.https_ports
        report = check_certificates(devices, label, days, https_ports=ports)
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as exc:
        typer.echo(t("cli.error_prefix", error=exc), err=True)
        raise typer.Exit(2) from exc
    if format == "json":
        typer.echo(json.dumps(report.to_dict(), indent=2))
    else:
        print_certificates(report, console)
    raise typer.Exit(0 if report.clear else EXIT_CHANGED)


@app.command()
def version() -> None:
    """Show version information."""
    rprint(f"[bold cyan]hostcensus[/bold cyan] [green]v{HOSTCENSUS_VERSION}[/green]")
    rprint(t("cli.version_tagline"))


@app.command()
def profiles(config: Path = typer.Option(DEFAULT_PROFILE_CONFIG, "--config")) -> None:
    """List validated named profiles without target traffic."""
    try:
        config = default_path(config, DEFAULT_PROFILE_CONFIG, LEGACY_PROFILE_CONFIG)
        entries = load_profiles(config)
        for profile in entries.values():
            select_services(load_services(config), profile.services, profile.ports)
        typer.echo(
            json.dumps({name: asdict(profile) for name, profile in entries.items()}, indent=2)
        )
    except ConfigError as e:
        typer.echo(t("cli.error_prefix", error=e), err=True)
        raise typer.Exit(2) from e


@app.command()
def preflight(
    network: list[str] | None = typer.Argument(None),
    targets_file: Path | None = typer.Option(None, "--targets-file"),
    profile: str | None = typer.Option(None, "--profile"),
    config: Path | None = typer.Option(None, "--config"),
    backend: Literal["asyncio", "nmap"] | None = typer.Option(None, "--backend"),
    services: str | None = typer.Option(None, "--services"),
    ports: str | None = typer.Option(None, "--ports"),
    exclude: list[str] | None = typer.Option(None, "--exclude"),
    max_hosts: int | None = typer.Option(None, "--max-hosts", min=1, max=MAX_STREAM_HOSTS),
    concurrency: int | None = typer.Option(
        None, "--concurrency", min=1, max=MAX_CONCURRENCY, help="Probes in flight to plan for"
    ),
    output: Path | None = typer.Option(None, "--output", "-o"),
    save_snapshot: Path | None = typer.Option(None, "--save-snapshot"),
    history: Path | None = typer.Option(None, "--history"),
    tls_ca_file: Path | None = typer.Option(None, "--tls-ca-file", envvar="HOSTCENSUS_TLS_CA_FILE"),
) -> None:
    """Check target limits, backend availability and destinations without scanning."""
    options = ScanOptions(
        network=network,
        targets_file=targets_file,
        profile=profile,
        config=config,
        backend=backend or "asyncio",
        services=services,
        ports=ports,
        exclude=exclude,
        max_hosts=max_hosts or MAX_HOSTS,
        concurrency=concurrency or DEFAULT_CONCURRENCY,
        output=output,
        save_snapshot=save_snapshot,
        history=history,
        tls_ca_file=tls_ca_file,
    )
    given = {"backend": backend, "max_hosts": max_hosts, "concurrency": concurrency}
    result = plan_checks(
        options, build_plan(options, {name for name, value in given.items() if value is not None})
    )
    typer.echo(json.dumps(result, indent=2))
    if any(check["status"] == "error" for check in result["checks"]):
        raise typer.Exit(1)
