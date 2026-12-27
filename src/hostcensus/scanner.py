# SPDX-FileCopyrightText: 2026 Thomas Vincent <thomasvincent@gmail.com>
# SPDX-License-Identifier: MIT

"""Host discovery and service checks.

The default backend uses plain asyncio sockets: TCP connects and an SNMPv3
discovery datagram, so it needs neither nmap nor root. The optional nmap
backend only replaces host discovery with an nmap ping sweep, which can find
hosts that expose none of the probed ports.
"""

from __future__ import annotations

# Deferred on Python 3.15 (PEP 810): only the nmap backend parses XML.
__lazy_modules__ = [
    "defusedxml.ElementTree",
    "rich.progress",
]

import asyncio
import concurrent.futures
import contextlib
import ipaddress
import logging
import math
import re
import shutil
import socket
import threading
from collections.abc import Awaitable, Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from typing import Literal

from defusedxml.ElementTree import ParseError, fromstring
from rich.progress import Progress, TaskID

from hostcensus.config import CONNECT_TIMEOUT, DEFAULT_SERVICES
from hostcensus.models import LEGACY_FLAGS, Device, Service, ServiceSpec
from hostcensus.probes import (
    PROBES,
    ProbeContext,
    ProbeResult,
    SnmpCredentials,
    clean,
    tcp_state,
)
from hostcensus.targets import (
    MAX_HOSTS,
    MAX_STREAM_HOSTS,
    Network,
    TargetSet,
    canonical_network,
    expand_targets,
    validate_target,
)

logger = logging.getLogger(__name__)

Backend = Literal["asyncio", "nmap"]

# Per-host cap inside nmap so one unresponsive host cannot hang a sweep.
NMAP_HOST_TIMEOUT = "30s"
# One nmap process for a full prefix. The subprocess deadline grows by this
# much for every NMAP_BATCH addresses, which matches the old per-batch ceiling.
NMAP_BATCH = 256
NMAP_TIMEOUT = 35
# XML for a /16 of live hosts is a few tens of MB; refuse anything larger.
NMAP_MAX_OUTPUT = 64 * 1024 * 1024
DEFAULT_TIMEOUT = 1.0
# The CLI's whole-scan limit, nmap sweep included. A /16 at the default
# concurrency finishes well inside it; a stalled network does not run forever.
DEFAULT_DEADLINE = 3600.0
MAX_DEADLINE = 7 * 24 * 3600.0
DEFAULT_CONCURRENCY = 256
# Every socket in flight is a file descriptor.
MAX_CONCURRENCY = 4096
# Hosts being scanned at once is bounded by the probes they queue, in multiples
# of the concurrency. One host's slowest probe then never leaves slots idle.
QUEUE_DEPTH = 4
# Connects that decide whether a host is worth probing with --discover. A
# refused connection counts, so a host needs none of these ports open.
DISCOVERY_PORTS = (22, 80, 443, 445, 3389)
MAX_RETRIES = 10
# Hosts x services in one run, so --ports and the config cannot multiply a
# /16 into millions of probes.
MAX_PROBES = 524288
# The same limit for a streamed scan, which holds no results: a /8 on 16 ports.
MAX_STREAM_PROBES = 2**28
# A probe may connect twice (HTTPS retry) and read once; this is its hard
# ceiling in units of that probe's own timeout.
PROBE_BUDGET = 4
HOSTNAME_TIMEOUT = 2.0
HOST_DOWN = "Host is down"
# Port states that prove something on the host answered.
ANSWERED = frozenset({"open", "closed"})
# File descriptors kept free for stdio, logging, pysnmp and the event loop.
FD_HEADROOM = 64


# Reverse DNS names in the wild also use underscores.
_PTR_NAME = re.compile(r"\w(?:[\w.-]{0,251}\w)?", re.ASCII)
# Concurrent forward and reverse lookups; each occupies a resolver thread.
DNS_CONCURRENCY = 16


class BackendUnavailableError(RuntimeError):
    """The requested backend cannot run on this machine."""


def _nmap_executable() -> str:
    """Absolute path of the nmap executable on PATH."""
    executable = shutil.which("nmap")
    if executable is None:
        raise BackendUnavailableError("nmap is not available: no nmap executable on PATH")
    return executable


def requested_addresses(hosts: Iterable[str]) -> int:
    """How many addresses nmap must report for these arguments: a prefix counts all of them."""
    return sum(
        ipaddress.ip_network(host, strict=False).num_addresses if "/" in host else 1
        for host in hosts
    )


def parse_nmap_hosts(document: bytes, requested: int) -> list[str]:
    """Addresses of hosts nmap's XML output reports as up.

    nmap exits 0 even when it scanned nothing, for example for a hostname
    it cannot resolve, so a run whose hosts total is below ``requested``
    fails instead of reporting every target down. defusedxml refuses entity
    expansion and external references, so a malformed or hostile document
    fails instead of exhausting memory.
    """
    try:
        root = fromstring(document)
    except (ParseError, ValueError) as e:
        raise BackendUnavailableError(f"Nmap discovery failed: unreadable XML ({e})") from e
    stats = root.find("runstats/hosts")
    total = "" if stats is None else stats.get("total", "")
    if not total.isdecimal() or int(total) < requested:
        raise BackendUnavailableError(
            f"Nmap discovery failed: nmap reported {total or 'no'} of {requested} "
            "requested addresses"
        )
    up: list[str] = []
    for host in root.iter("host"):
        status = host.find("status")
        if status is None or status.get("state") != "up":
            continue
        addresses = [
            a.get("addr", "")
            for a in host.findall("address")
            if a.get("addrtype") in ("ipv4", "ipv6")
        ]
        up.extend(addresses[:1])
    return up


async def _read_bounded(stream: asyncio.StreamReader, limit: int) -> bytes:
    chunks: list[bytes] = []
    size = 0
    while chunk := await stream.read(65536):
        size += len(chunk)
        if size > limit:
            raise ValueError(f"output exceeded {limit} bytes")
        chunks.append(chunk)
    return b"".join(chunks)


async def _run_nmap(executable: str, hosts: list[str], ipv6: bool, deadline: float) -> list[str]:
    """Run one ping sweep and return the addresses that answered.

    The argv is fixed apart from targets, which validate_target already
    restricted to addresses, prefixes and DNS names; no shell is involved.
    """
    options = ["-6"] if ipv6 else []
    options += ["-sn", "-T4", "--host-timeout", NMAP_HOST_TIMEOUT, "-oX", "-"]
    try:
        async with asyncio.timeout(deadline):
            process = await asyncio.create_subprocess_exec(
                executable,
                *options,
                *hosts,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
            )
            try:
                if process.stdout is None:  # pragma: no cover - PIPE always sets it
                    raise ValueError("no output stream")
                output = await _read_bounded(process.stdout, NMAP_MAX_OUTPUT)
                status = await process.wait()
            finally:
                if process.returncode is None:
                    process.kill()
                    await process.wait()
    except TimeoutError as e:
        raise BackendUnavailableError(
            f"Nmap discovery failed: no result within {deadline:g}s"
        ) from e
    except (OSError, ValueError) as e:
        raise BackendUnavailableError(f"Nmap discovery failed: {e}") from e
    if status != 0:
        raise BackendUnavailableError(f"Nmap discovery failed: nmap exited with status {status}")
    return parse_nmap_hosts(output, requested_addresses(hosts))


def nmap_deadline(host_count: int) -> int:
    """Subprocess deadline for one nmap process covering host_count addresses."""
    batches = max(1, math.ceil(host_count / NMAP_BATCH))
    return NMAP_TIMEOUT * batches


async def nmap_sweep(
    targets: Sequence[str], network: str, *, prefix: Network | None = None
) -> set[str]:
    """Return the targets that answer an nmap ping sweep.

    Without root, nmap substitutes TCP connects to ports 80 and 443 for ICMP.
    A full prefix is one process. Exclusions and partial lists stay in batches
    of NMAP_BATCH, each with a fixed NMAP_TIMEOUT deadline. ``prefix`` says the
    targets are the usable hosts of that prefix, one block of a larger network.
    """
    executable = _nmap_executable()
    ipv6 = all(":" in target for target in targets)
    batches: list[tuple[list[str], float]]
    if prefix is None and "/" in network and list(targets) == expand_targets(network):
        prefix = canonical_network(network)
    if prefix is not None:
        # Canonical CIDR: nmap reads netmask forms such as /255.255.255.0 as
        # hostnames and scans nothing, and an IPv4-mapped prefix is swept as IPv4.
        batches = [([str(prefix)], nmap_deadline(len(targets)))]
    else:
        batches = [
            (list(targets[index : index + NMAP_BATCH]), NMAP_TIMEOUT)
            for index in range(0, len(targets), NMAP_BATCH)
        ]
    up: list[str] = []
    for hosts, deadline in batches:
        up.extend(await _run_nmap(executable, hosts, ipv6, deadline))
    return set(up) if "/" in network else set(up) & set(targets)


def ensure_file_limit(concurrency: int) -> None:
    """Make room for one socket per in-flight probe, or refuse to start.

    macOS defaults to a 256-descriptor soft limit, the same as the default
    concurrency. Raise the soft limit toward the hard limit when needed.
    """
    try:
        import resource
    except ImportError:  # pragma: no cover - Windows has no RLIMIT_NOFILE
        return
    needed = concurrency + FD_HEADROOM
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    if soft == resource.RLIM_INFINITY or soft >= needed:
        return
    target = needed if hard == resource.RLIM_INFINITY else min(needed, hard)
    if target > soft:
        with contextlib.suppress(ValueError, OSError):
            resource.setrlimit(resource.RLIMIT_NOFILE, (target, hard))
            soft = target
    if soft < needed:
        raise ValueError(
            f"--concurrency {concurrency} needs {needed} open files but the limit is {soft}; "
            f"lower --concurrency or raise the limit (ulimit -n)"
        )


# The address a target's probes use, and the DNS name when the target was one.
type Resolved = tuple[str, str | None]


def _in_daemon_thread[T](call: Callable[[], T]) -> asyncio.Future[T]:
    """Run a blocking call on its own daemon thread.

    getaddrinfo and gethostbyaddr cannot be cancelled. On the default
    executor, asyncio.run() and interpreter exit both wait for a hung call,
    so --deadline would not bound the run. A daemon thread is abandoned
    instead, and its late result is dropped once the loop has closed.
    """
    outcome: concurrent.futures.Future[T] = concurrent.futures.Future()

    def run() -> None:
        if not outcome.set_running_or_notify_cancel():
            return
        try:
            outcome.set_result(call())
        except BaseException as e:  # the waiting side would hang without a result
            outcome.set_exception(e)

    threading.Thread(target=run, name="hostcensus-blocking-call", daemon=True).start()
    return asyncio.wrap_future(outcome)


async def _lookup[T](slots: asyncio.Semaphore | None, call: Callable[[], T]) -> T:
    """Run one blocking resolver call in a lookup slot, giving up after HOSTNAME_TIMEOUT.

    The deadline starts once a slot is free, so a long queue does not expire
    lookups that never ran. The slot is freed when the resolver thread
    finishes rather than when the caller stops waiting, so lookups that
    outlive their deadline still count toward the limit.
    """
    slots = slots or asyncio.Semaphore(1)
    await slots.acquire()
    try:
        lookup = _in_daemon_thread(call)
    except BaseException:
        slots.release()
        raise

    def finished(done: asyncio.Future[T]) -> None:
        slots.release()
        if not done.cancelled():
            done.exception()  # retrieved, so an abandoned failure is not logged

    lookup.add_done_callback(finished)
    async with asyncio.timeout(HOSTNAME_TIMEOUT):
        return await asyncio.shield(lookup)


async def resolve_hostname(ip: str, lookups: asyncio.Semaphore | None = None) -> str:
    """Reverse DNS name for ip, or "" when there is none or it is not a plain name.

    PTR data comes from whoever controls the reverse zone, so a name with
    anything but hostname characters is dropped rather than printed.
    """
    try:
        name, _, _ = await _lookup(lookups, lambda: socket.gethostbyaddr(ip))
    except OSError as e:
        logger.debug(f"Could not resolve hostname for {ip}: {e}")
        return ""
    name = name.rstrip(".")
    return name if _PTR_NAME.fullmatch(name) else ""


async def resolve_address(target: str, lookups: asyncio.Semaphore | None = None) -> Resolved:
    """Return (address to probe, DNS name or None) for an IP or a hostname.

    A hostname is resolved once per host so every probe reaches the same
    address; resolving per connection would let round-robin or rebinding
    DNS answers send probes for one host to different machines.
    """
    try:
        return str(ipaddress.ip_address(target)), None
    except ValueError:
        pass
    infos = await _lookup(
        lookups, lambda: socket.getaddrinfo(target, None, type=socket.SOCK_STREAM)
    )
    if not infos:
        raise OSError(f"no address for {target}")
    return str(infos[0][4][0]), target


def check_probe_count(hosts: int, services: int, limit: int) -> None:
    """Refuse a scan whose hosts times services exceed the limit."""
    if hosts * services > limit:
        raise ValueError(
            f"Scan too large: {hosts} hosts x {services} services = "
            f"{hosts * services} probes (max {limit}); narrow the range or the services"
        )


class ScanDeadlineError(Exception):
    """The whole scan ran past its deadline; ``devices`` holds the hosts that finished."""

    def __init__(self, devices: list[Device], deadline: float) -> None:
        super().__init__(f"scan stopped at its {deadline:g}s deadline")
        self.devices = devices
        self.deadline = deadline


class RateLimiter:
    """Spaces probe starts evenly, so a scan never exceeds a rate per second.

    Belongs to the event loop it was created in.
    """

    # Timers fire late, so high rates need to catch up a little. More than this
    # is not made up: a stalled loop must not end in a burst.
    CATCH_UP = 0.01

    def __init__(self, rate: float) -> None:
        self.interval = 1 / rate
        self.loop = asyncio.get_running_loop()
        self._next = 0.0
        self._turn = asyncio.Lock()

    async def wait(self) -> None:
        async with self._turn:
            delay = self._next - self.loop.time()
            if delay > 0:
                await asyncio.sleep(delay)
            started = max(self._next, self.loop.time() - self.CATCH_UP)
            self._next = started + self.interval


class _Outbox:
    """Hands finished hosts to a callback that may block, off the event loop.

    Written on the loop, a reader that stops reading a pipe would freeze the
    scan: probes in flight would time out and --deadline could not fire.
    """

    # Hosts that may wait to be written before the scan slows down for them.
    BACKLOG = 1024

    def __init__(self, emit: Callable[[Device], None]) -> None:
        self._emit = emit
        self._pending: list[Device] = []
        self._writing: asyncio.Future[None] | None = None
        self._failure: BaseException | None = None

    async def put(self, device: Device) -> None:
        self._check()
        self._pending.append(device)
        if self._writing is None:
            self._write_pending()
        while self._writing is not None and len(self._pending) >= self.BACKLOG:
            await asyncio.wait([self._writing])
            self._check()

    async def flush(self) -> None:
        """Wait until everything handed over is written."""
        while self._writing is not None:
            await asyncio.wait([self._writing])
        self._check()

    def _check(self) -> None:
        """Raise the failure of an earlier write."""
        if self._failure is not None:
            raise self._failure

    def _write_pending(self) -> None:
        batch, self._pending = self._pending, []

        def write() -> None:
            for device in batch:
                self._emit(device)

        self._writing = _in_daemon_thread(write)
        self._writing.add_done_callback(self._written)

    def _written(self, done: asyncio.Future[None]) -> None:
        self._writing = None
        self._failure = done.exception()
        if self._failure is None and self._pending:
            try:
                self._write_pending()
            except RuntimeError as e:  # no thread could be started
                self._failure = e


@dataclass(slots=True)
class _Run:
    """Limits and progress shared by the workers of one scan."""

    probes: asyncio.Semaphore
    lookups: asyncio.Semaphore
    hosts: asyncio.Semaphore
    emit: Callable[[int, Device], Awaitable[None]]
    progress: Progress | None
    task: TaskID | None
    finished: int = 0

    async def done(self, index: int, device: Device) -> None:
        await self.emit(index, device)
        self.finished += 1
        if self.progress and self.task is not None:
            self.progress.update(self.task, advance=1)


class NetworkScanner:
    """Async network scanner."""

    def __init__(
        self,
        *,
        backend: Backend = "asyncio",
        timeout: float = DEFAULT_TIMEOUT,
        concurrency: int = DEFAULT_CONCURRENCY,
        services: Iterable[ServiceSpec] = DEFAULT_SERVICES,
        snmp: SnmpCredentials | None = None,
        tls_ca_file: str | None = None,
        max_hosts: int = MAX_HOSTS,
        exclusions: Iterable[str] = (),
        deadline: float | None = None,
        max_rate: float | None = None,
        reverse_dns: bool = True,
        discover: bool = False,
        retries: int = 0,
    ) -> None:
        if not 1 <= concurrency <= MAX_CONCURRENCY:
            raise ValueError(f"concurrency must be from 1 to {MAX_CONCURRENCY}")
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("timeout must be positive")
        if not 1 <= max_hosts <= MAX_STREAM_HOSTS:
            raise ValueError(f"host limit must be from 1 to {MAX_STREAM_HOSTS}")
        if max_rate is not None and (not math.isfinite(max_rate) or max_rate <= 0):
            raise ValueError("max rate must be positive")
        if not 0 <= retries <= MAX_RETRIES:
            raise ValueError(f"retries must be from 0 to {MAX_RETRIES}")
        if discover and backend == "nmap":
            raise ValueError("the nmap backend already discovers hosts; drop --discover")
        self.discover = discover
        self.retries = retries
        if deadline is not None and (not math.isfinite(deadline) or deadline <= 0):
            raise ValueError("deadline must be positive")
        self.deadline = deadline
        self.max_rate = max_rate
        self.reverse_dns = reverse_dns
        self._limiter: RateLimiter | None = None
        self.max_hosts = max_hosts
        self.exclusions = tuple(exclusions)
        self.backend = backend
        self.timeout = timeout
        self.concurrency = concurrency
        self.services = tuple(services)
        for spec in self.services:
            if spec.timeout is not None and (not math.isfinite(spec.timeout) or spec.timeout <= 0):
                raise ValueError(f"timeout for {spec.name} must be positive")
        self.context = ProbeContext(timeout=timeout, snmp=snmp, tls_ca_file=tls_ca_file)
        if snmp is not None:
            # Load pysnmp now; its first import takes about a second and would
            # otherwise count against the first SNMP probe's time budget.
            import pysnmp.hlapi.v3arch.asyncio  # noqa: F401
        if backend == "nmap":
            # Fail before any scanning starts if nmap cannot be driven.
            _nmap_executable()

    async def scan_device(
        self,
        ip: str,
        *,
        probes: asyncio.Semaphore | None = None,
        known_up: bool = False,
        lookups: asyncio.Semaphore | None = None,
        resolved: Resolved | None = None,
        hosts: asyncio.Semaphore | None = None,
    ) -> Device:
        """Probe every configured service on one host.

        Args:
            ip: IP address or hostname to scan
            probes: shared limit on probes in flight across hosts
            known_up: host discovery already saw the host, even if no probe answers
            lookups: shared limit on DNS lookups in flight across hosts
            resolved: (address, DNS name) already resolved for a hostname target,
                so discovery and probes reach the same address
            hosts: shared limit on hosts whose services are being probed; it does
                not cover discovery, which queues only a few connects per host

        Returns:
            Device object with scan results
        """
        device = Device(ip=ip)
        try:
            validate_target(ip)
        except ValueError as e:
            device.errors.append(str(e))
            return device

        try:
            address, server_name = resolved or await resolve_address(ip, lookups)
        except OSError as e:
            return self._unresolved(ip, e)
        device.address = address

        limit = probes or asyncio.Semaphore(self.concurrency)
        if self.discover and not known_up:
            answered = await self._answers(address, limit)
            if answered is False:
                device.errors.append(HOST_DOWN)
                return device
            known_up = answered is True
        tasks: list[asyncio.Task[Service]] = []
        async with hosts or contextlib.nullcontext(), asyncio.TaskGroup() as tg:
            for spec in self.services:
                tasks.append(tg.create_task(self._probe(address, server_name, spec, limit, device)))

        device.services = [t.result() for t in tasks]
        open_names = {s.name for s in device.open_services}
        for flag in LEGACY_FLAGS:
            setattr(device, flag, flag in open_names)
        # Only an answer proves the host is up. A probe that failed locally or
        # hit its deadline says nothing, so such a host is not reported down.
        device.alive = known_up or any(s.state in ANSWERED for s in device.services)
        if device.alive and self.reverse_dns:
            device.hostname = await resolve_hostname(address, lookups)
        elif not device.alive and all(s.state == "filtered" for s in device.services):
            device.errors.append(HOST_DOWN)
        return device

    async def _answers(self, address: str, limit: asyncio.Semaphore) -> bool | None:
        """Whether any discovery port answers, open or refused.

        None means nothing answered but a connect failed on this machine, which
        proves nothing about the host: it must be probed, not called up or down.
        """

        async def connect(port: int) -> bool | None:
            async with limit:
                await self._pace()
                try:
                    return await tcp_state(address, port, CONNECT_TIMEOUT) in ANSWERED
                except OSError:
                    return None

        for _ in range(self.retries + 1):
            answers = await asyncio.gather(*map(connect, DISCOVERY_PORTS))
            if any(answers):
                return True
            if None in answers:
                return None
        return False

    async def _pace(self) -> None:
        """Wait for this probe's turn under --max-rate."""
        if self.max_rate is None:
            return
        if self._limiter is None or self._limiter.loop is not asyncio.get_running_loop():
            self._limiter = RateLimiter(self.max_rate)
        await self._limiter.wait()

    def _unresolved(self, ip: str, error: OSError) -> Device:
        """A hostname target that did not resolve: every service is unknown, not down."""
        return Device(
            ip=ip,
            errors=[f"Cannot resolve {ip}: {clean(str(error)) or type(error).__name__}"],
            services=[Service(s.name, s.port, s.protocol, "unknown") for s in self.services],
        )

    async def _probe(
        self,
        address: str,
        server_name: str | None,
        spec: ServiceSpec,
        limit: asyncio.Semaphore,
        device: Device,
    ) -> Service:
        budget = self.timeout if spec.timeout is None else spec.timeout
        context = replace(self.context, timeout=budget, server_name=server_name)
        probe, _ = PROBES[spec.probe]
        async with limit:
            try:
                # Only silence is worth repeating: a lost packet looks the same.
                for _ in range(self.retries + 1):
                    await self._pace()
                    async with asyncio.timeout(budget * PROBE_BUDGET):
                        result = await probe(address, spec.port, context)
                    if result.state != "filtered":
                        break
            except TimeoutError:
                device.errors.append(f"Error checking port {spec.port}: probe timed out")
                result = ProbeResult("unknown")
            except Exception as e:
                message = str(e) or type(e).__name__
                if self.context.snmp:
                    message = self.context.snmp.redact(message)
                device.errors.append(f"Error checking port {spec.port}: {message}")
                result = ProbeResult("unknown")
        return Service(
            spec.name, spec.port, spec.protocol, result.state, result.version, result.details
        )

    async def scan_network(self, network: str, progress: Progress | None = None) -> list[Device]:
        """Scan an entire network and return every host.

        Args:
            network: Network in CIDR notation (e.g., "192.168.1.0/24"), IP, or hostname
            progress: Optional Rich progress bar

        Returns:
            List of scanned devices, in address order

        Raises:
            ValueError: if the target is malformed or larger than MAX_HOSTS
            ScanDeadlineError: the scan, including any nmap sweep, outlasted
                the deadline; it carries the hosts that finished, in address order
        """
        targets = TargetSet.parse(network, min(self.max_hosts, MAX_HOSTS), self.exclusions)
        results: list[Device | None] = [None] * len(targets)

        async def keep(index: int, device: Device) -> None:
            results[index] = device

        try:
            await self._scan(targets, keep, progress, MAX_PROBES)
        except ScanDeadlineError as e:
            e.devices = [device for device in results if device is not None]
            raise
        return [device for device in results if device is not None]

    async def stream_network(
        self, network: str, emit: Callable[[Device], None], progress: Progress | None = None
    ) -> int:
        """Scan a network of up to MAX_STREAM_HOSTS, handing each host over as it finishes.

        Nothing is kept once ``emit`` returns, so memory does not grow with
        the network. Hosts arrive in completion order. ``emit`` runs on another
        thread, one call at a time, so it may block without stalling probes. An
        OSError from ``emit`` stops the scan and is raised unchanged. The
        deadline ends the probing; finished hosts are still handed over after
        it, which takes as long as ``emit`` does.

        Returns:
            How many hosts were scanned

        Raises:
            ValueError: if the target is malformed or larger than max_hosts
            ScanDeadlineError: the deadline passed; every finished host was emitted
        """
        targets = TargetSet.parse(network, self.max_hosts, self.exclusions)
        outbox = _Outbox(emit)
        try:
            await self._scan(
                targets,
                lambda _, device: outbox.put(device),
                progress,
                MAX_STREAM_PROBES,
                outbox.flush,
            )
        except Exception:
            # Keep the hosts that did finish. A failed write is raised as itself.
            await outbox.flush()
            raise
        await outbox.flush()
        return len(targets)

    async def _scan(
        self,
        targets: TargetSet,
        emit: Callable[[int, Device], Awaitable[None]],
        progress: Progress | None,
        max_probes: int,
        flush: Callable[[], Awaitable[None]] | None = None,
    ) -> None:
        check_probe_count(len(targets), len(self.services), max_probes)
        ensure_file_limit(self.concurrency)
        logger.info(f"Scanning {len(targets)} hosts...")
        run = _Run(
            asyncio.Semaphore(self.concurrency),
            asyncio.Semaphore(DNS_CONCURRENCY),
            asyncio.Semaphore(self._hosts_at_once(len(self.services))),
            emit,
            progress,
            progress.add_task("[cyan]Scanning network...", total=len(targets))
            if progress
            else None,
        )
        limit = asyncio.timeout(self.deadline)
        try:
            async with limit:
                if self.backend == "nmap":
                    await self._scan_swept(targets, run, flush)
                else:
                    await self._scan_hosts(enumerate(targets), len(targets), run)
        except TimeoutError:
            if not limit.expired():
                raise
            # Cancelling the workers stops their probes and any nmap process.
            raise ScanDeadlineError([], self.deadline or 0) from None
        if run.finished != len(targets):
            raise asyncio.CancelledError("Inventory worker cancelled before completion")

    def _hosts_at_once(self, probes_per_host: int) -> int:
        queue = QUEUE_DEPTH * self.concurrency
        return max(1, min(self.concurrency, queue // max(1, probes_per_host)))

    async def _scan_hosts(
        self,
        hosts: Iterable[tuple[int, str]],
        count: int,
        run: _Run,
        swept: set[str] | None = None,
        resolved: Resolved | None = None,
    ) -> None:
        """Probe hosts with a fixed pool of workers that share one iterator."""
        pending = iter(hosts)

        async def worker() -> None:
            for index, ip in pending:
                if swept is not None and ip not in swept:
                    await run.done(index, Device(ip=ip, errors=[HOST_DOWN]))
                    continue
                device = await self.scan_device(
                    ip,
                    probes=run.probes,
                    known_up=swept is not None,
                    lookups=run.lookups,
                    resolved=resolved,
                    hosts=run.hosts,
                )
                await run.done(index, device)

        queued = len(DISCOVERY_PORTS) if self.discover else len(self.services)
        workers = min(count, self._hosts_at_once(queued))
        try:
            async with asyncio.TaskGroup() as tg:
                for _ in range(workers):
                    tg.create_task(worker())
        except* OSError as group:
            # Probe errors are recorded per host, so this came from emit: one
            # full disk or closed pipe, reported once per worker that hit it.
            failure = group
            while isinstance(failure.exceptions[0], ExceptionGroup):
                failure = failure.exceptions[0]
            error = failure.exceptions[0]
        else:
            return
        raise error

    async def _scan_swept(
        self, targets: TargetSet, run: _Run, flush: Callable[[], Awaitable[None]] | None = None
    ) -> None:
        """Find hosts with nmap first, then probe the ones that answered."""
        if targets.name is not None:
            # Resolve once, before discovery: letting nmap resolve the name
            # again could reach a different machine than the probes do
            # under round-robin or rebinding DNS.
            try:
                resolved = await resolve_address(targets.name, run.lookups)
            except OSError as e:
                await run.done(0, self._unresolved(targets.name, e))
                return
            address = resolved[0]
            swept = {targets.name} if await nmap_sweep([address], address) else set()
            await self._scan_hosts([(0, targets.name)], 1, run, swept, resolved)
            return
        start = 0
        for prefix, hosts in targets.blocks():
            if start and flush is not None:
                await flush()  # a failed write must not wait for another sweep
            swept = await nmap_sweep(hosts, str(prefix or hosts[0]), prefix=prefix)
            await self._scan_hosts(enumerate(hosts, start), len(hosts), run, swept)
            start += len(hosts)
