# SPDX-FileCopyrightText: 2026 Thomas Vincent <thomasvincent@gmail.com>
# SPDX-License-Identifier: MIT

"""Address ranges, streamed scans, rate limiting and the jsonl format."""

import asyncio
import errno
import io
import ipaddress
import itertools
import json
import signal
import subprocess
import sys
import threading
import time

import pytest
from conftest import validator
from hypothesis import given
from hypothesis import strategies as st
from test_scanner import FakeNmap
from typer.testing import CliRunner

from hostcensus import cli, scanner
from hostcensus.config import DEFAULT_SERVICES
from hostcensus.diff import SnapshotError, compare, load_inventory
from hostcensus.models import Device, Service
from hostcensus.scanner import HOST_DOWN, BackendUnavailableError, NetworkScanner, ScanDeadlineError
from hostcensus.stream import StreamWriter, stream_document
from hostcensus.targets import MAX_STREAM_HOSTS, AddressRange, TargetSet

SSH = DEFAULT_SERVICES[:1]
runner = CliRunner()


def fake_scan(monkeypatch, make=Device):
    async def scan_device(self, ip, **kwargs):
        await asyncio.sleep(0)
        return make(ip)

    monkeypatch.setattr(NetworkScanner, "scan_device", scan_device)


def observed(ip):
    """.1 answers, .2 could not be observed, everything else is silent."""
    match ip.rsplit(".", 1)[1]:
        case "1":
            services = [Service("ssh", 22, "tcp", "open", "OpenSSH_10.0")]
            return Device(ip, alive=True, ssh=True, services=services, address=ip)
        case "2":
            services = [Service("ssh", 22, "tcp", "unknown")]
            return Device(ip, errors=["probe timed out"], services=services, address=ip)
    return Device(ip, errors=[HOST_DOWN], address=ip)


# --- targets ---------------------------------------------------------------


def test_a_slash_8_is_counted_and_filtered_without_being_enumerated():
    started = time.perf_counter()
    targets = TargetSet.parse("10.0.0.0/8", MAX_STREAM_HOSTS, ["10.1.0.0/16", "10.0.0.1"])

    assert len(targets) == 2**24 - 2 - 2**16 - 1
    assert next(iter(targets)) == "10.0.0.2"
    assert time.perf_counter() - started < 0.5


def test_an_ipv6_exclusion_covering_every_mapped_address_excludes_ipv4():
    with pytest.raises(ValueError, match="No targets remain"):
        TargetSet.parse("192.0.2.0/24", exclusions=["::/0"])
    # Narrower IPv6 exclusions say nothing about IPv4 hosts.
    assert len(TargetSet.parse("192.0.2.0/24", exclusions=["2001:db8::/32"])) == 254


@given(
    st.integers(0, 60), st.integers(0, 60), st.integers(0, 60), st.integers(0, 60), st.booleans()
)
def test_removing_a_range_matches_set_difference(a, b, c, d, same_version):
    held = AddressRange(4, min(a, b), max(a, b))
    hole = AddressRange(4 if same_version else 6, min(c, d), max(c, d))
    left = [value for part in held.without(hole) for value in range(part.first, part.last + 1)]
    removed = set(range(hole.first, hole.last + 1)) if same_version else set()

    assert left == [v for v in range(held.first, held.last + 1) if v not in removed]


@pytest.mark.parametrize("network", ["10.0.0.0/22", "2001:db8::/118"])
def test_blocks_cover_every_host_once_in_order(network):
    targets = TargetSet.parse(network)
    blocks = list(targets.blocks(256))

    assert [ip for _, hosts in blocks for ip in hosts] == list(targets)
    assert len(blocks) == 4
    for prefix, hosts in blocks:
        assert all(ipaddress.ip_address(ip) in prefix for ip in hosts)


def test_blocks_of_a_filtered_network_have_no_prefix():
    targets = TargetSet.parse("10.0.0.0/24", exclusions=["10.0.0.9"])
    assert [(prefix, len(hosts)) for prefix, hosts in targets.blocks(128)] == [
        (None, 128),
        (None, 125),
    ]


# --- scanning --------------------------------------------------------------


async def test_stream_hands_over_every_host_beyond_the_in_memory_limit(monkeypatch):
    fake_scan(monkeypatch)
    engine = NetworkScanner(services=SSH, max_hosts=2**17)
    seen = set()

    assert await engine.stream_network("10.0.0.0/15", lambda d: seen.add(d.ip)) == 2**17 - 2
    assert len(seen) == 2**17 - 2
    with pytest.raises(ValueError, match="Network too large"):
        await engine.scan_network("10.0.0.0/15")


async def test_a_failing_writer_stops_the_scan_with_its_own_error(monkeypatch):
    fake_scan(monkeypatch)
    calls = []

    def full(device):
        calls.append(device.ip)
        raise OSError(errno.ENOSPC, "No space left on device")

    with pytest.raises(OSError, match="No space left") as caught:
        await NetworkScanner(services=SSH, concurrency=4).stream_network("10.0.0.0/24", full)
    assert caught.value.errno == errno.ENOSPC
    assert len(calls) <= 4


async def test_stream_deadline_keeps_what_was_emitted(monkeypatch):
    async def scan_device(self, ip, **kwargs):
        if not ip.endswith(".1"):
            await asyncio.sleep(60)
        return Device(ip)

    monkeypatch.setattr(NetworkScanner, "scan_device", scan_device)
    seen = []
    with pytest.raises(ScanDeadlineError):
        await NetworkScanner(services=SSH, deadline=0.2).stream_network(
            "10.0.0.0/29", lambda d: seen.append(d.ip)
        )
    assert seen == ["10.0.0.1"]


async def test_nmap_sweeps_a_large_network_block_by_block(tmp_path, monkeypatch):
    nmap = FakeNmap(tmp_path, monkeypatch)
    nmap.up(["10.1.0.0"])
    fake_scan(monkeypatch, lambda ip: Device(ip, alive=True))
    alive = []
    engine = NetworkScanner(backend="nmap", services=SSH, max_hosts=2**17)
    await engine.stream_network("10.0.0.0/15", lambda d: d.alive and alive.append(d.ip))

    assert [call[-1] for call in nmap.calls] == ["10.0.0.0/16", "10.1.0.0/16"]
    # Not a network address in the /15, so it is a host and must be probed.
    assert alive == ["10.1.0.0"]


async def test_max_rate_spaces_probe_starts(monkeypatch):
    starts = []

    async def probe(host, port, ctx):
        starts.append(time.perf_counter())
        return scanner.ProbeResult("closed")

    monkeypatch.setitem(scanner.PROBES, "ssh", (probe, "tcp"))
    engine = NetworkScanner(services=SSH, max_rate=100, reverse_dns=False)
    await engine.scan_network("127.0.0.0/28")

    assert len(starts) == 14
    assert starts[-1] - starts[0] >= 0.12


async def test_reverse_dns_can_be_turned_off(monkeypatch):
    async def probe(host, port, ctx):
        return scanner.ProbeResult("closed")

    def lookup(ip):
        raise AssertionError("looked up a name")

    monkeypatch.setitem(scanner.PROBES, "ssh", (probe, "tcp"))
    monkeypatch.setattr(scanner.socket, "gethostbyaddr", lookup)
    [device] = await NetworkScanner(services=SSH, reverse_dns=False).scan_network("127.0.0.1")
    assert (device.alive, device.hostname, device.errors) == (True, "", [])


@pytest.mark.parametrize("rate", [0, -1, float("nan"), float("inf")])
def test_max_rate_must_be_positive_and_finite(rate):
    with pytest.raises(ValueError, match="max rate"):
        NetworkScanner(max_rate=rate)


# --- jsonl -----------------------------------------------------------------


def test_jsonl_scan_matches_schema_and_loads_like_a_report(tmp_path, monkeypatch):
    fake_scan(monkeypatch, observed)
    out = tmp_path / "scan.jsonl"
    result = runner.invoke(
        cli.app, ["scan", "10.0.0.0/29", "--services", "ssh", "-f", "jsonl", "-o", str(out)]
    )

    assert result.exit_code == 0, result.output
    assert "6 hosts scanned, 1 responded, 1 could not be observed" in result.stderr
    records = [json.loads(line) for line in out.read_text().splitlines()]
    for record in records:
        validator("stream", published=True).validate(record)
        if record["type"] != "device":
            validator("stream").validate(record)
    # The closed copy cannot see through the device reference, so check those
    # records for undocumented fields the way a report's devices are checked.
    devices = [{k: v for k, v in r.items() if k != "type"} for r in records[1:-1]]
    report = {**records[0], "format": "hostcensus-report", "complete": True, "devices": devices}
    del report["type"]
    validator("report").validate(report)
    assert [r["type"] for r in records] == ["scan", "device", "device", "summary"]
    assert records[-1] == {
        "type": "summary",
        "complete": True,
        "hosts": 6,
        "responsive": 1,
        "hosts_with_errors": 1,
    }
    inventory = load_inventory(out)
    assert list(inventory.hosts) == ["10.0.0.1"]
    assert inventory.uncertain == {"10.0.0.2"}
    assert not compare(inventory, inventory).new_hosts


def test_jsonl_without_output_goes_to_stdout(monkeypatch):
    fake_scan(monkeypatch, observed)
    result = runner.invoke(cli.app, ["scan", "10.0.0.0/30", "--services", "ssh", "-f", "jsonl"])

    assert result.exit_code == 0
    assert [json.loads(line)["type"] for line in result.stdout.splitlines()] == [
        "scan",
        "device",
        "device",
        "summary",
    ]


def test_a_killed_scan_is_incomplete_not_unreadable(tmp_path, monkeypatch):
    fake_scan(monkeypatch, observed)
    out = tmp_path / "scan.jsonl"
    runner.invoke(
        cli.app, ["scan", "10.0.0.0/30", "--services", "ssh", "-f", "jsonl", "-o", str(out)]
    )
    lines = out.read_text().splitlines(keepends=True)
    out.write_text("".join(lines[:2]) + lines[2][:20])

    with pytest.raises(SnapshotError, match="--allow-partial"):
        load_inventory(out)
    assert list(load_inventory(out, allow_partial=True).hosts) == ["10.0.0.1"]


@pytest.mark.parametrize(
    "tail",
    [
        "not json\n",
        "[]\n",
        '{"type":"other"}\n',
        '{"type":"summary"}\n',
        '{"type":"summary","complete":true}\n{"type":"device"}\n',
    ],
)
def test_malformed_streams_are_rejected(tmp_path, monkeypatch, tail):
    fake_scan(monkeypatch, observed)
    out = tmp_path / "scan.jsonl"
    runner.invoke(
        cli.app, ["scan", "10.0.0.0/30", "--services", "ssh", "-f", "jsonl", "-o", str(out)]
    )
    out.write_text(out.read_text().splitlines(keepends=True)[0] + tail)

    with pytest.raises(SnapshotError):
        load_inventory(out)


def test_jsonl_deadline_exits_4_and_marks_the_summary(tmp_path, monkeypatch):
    async def stall(self, ip, **kwargs):
        await asyncio.sleep(60)

    monkeypatch.setattr(NetworkScanner, "scan_device", stall)
    out = tmp_path / "scan.jsonl"
    result = runner.invoke(
        cli.app, ["scan", "10.0.0.0/30", "--deadline", "1", "-f", "jsonl", "-o", str(out)]
    )

    assert result.exit_code == cli.EXIT_INCOMPLETE
    assert json.loads(out.read_text().splitlines()[-1])["complete"] is False


def test_jsonl_write_error_exits_1(tmp_path, monkeypatch):
    fake_scan(monkeypatch, observed)

    def full(self, device):
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(cli.StreamWriter, "add", full)
    result = runner.invoke(
        cli.app, ["scan", "10.0.0.0/30", "-f", "jsonl", "-o", str(tmp_path / "s.jsonl")]
    )
    assert result.exit_code == 1
    assert "No space left" in result.stderr


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["10.0.0.0/15", "--max-hosts", "131072"], "needs --format jsonl"),
        (["10.0.0.0/30", "-f", "jsonl", "--history", "h.sqlite3"], "cannot be combined"),
        (
            ["10.0.0.0/30", "-f", "jsonl", "-o", "s.jsonl", "--save-snapshot", "s.json"],
            "cannot be combined",
        ),
    ],
)
def test_limits_and_conflicts_are_refused_before_scanning(tmp_path, monkeypatch, args, message):
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(cli.app, ["scan", *args])
    assert result.exit_code == 2
    assert message in result.stderr
    assert not list(tmp_path.iterdir())


def test_profile_settings_reach_the_scanner(tmp_path, monkeypatch):
    config = tmp_path / "p.toml"
    config.write_text(
        '[profiles.wan]\nnetwork = "10.0.0.0/12"\nmax_hosts = 1048576\n'
        "max_rate = 500\nreverse_dns = false\n"
    )
    seen = {}

    class Recorder(NetworkScanner):
        def __init__(self, **kwargs):
            seen.update(kwargs)
            super().__init__(**kwargs)

        async def stream_network(self, network, emit, progress=None):
            return 0

    monkeypatch.setattr(cli, "NetworkScanner", Recorder)
    args = ["scan", "--profile", "wan", "--config", str(config), "-f", "jsonl"]
    assert runner.invoke(cli.app, args).exit_code == 0
    assert (seen["max_rate"], seen["reverse_dns"], seen["max_hosts"]) == (500, False, 1048576)
    assert runner.invoke(cli.app, [*args, "--max-rate", "9", "--dns"]).exit_code == 0
    assert (seen["max_rate"], seen["reverse_dns"]) == (9, True)


@pytest.mark.parametrize("setting", ["max_rate = 0", "max_rate = true", 'reverse_dns = "no"'])
def test_bad_profile_settings_are_rejected(tmp_path, setting):
    config = tmp_path / "p.toml"
    config.write_text(f'[profiles.x]\nnetwork = "10.0.0.0/30"\n{setting}\n')
    result = runner.invoke(cli.app, ["profiles", "--config", str(config)])
    assert result.exit_code == 2


def test_jsonl_extension_alone_still_writes_a_report(tmp_path, monkeypatch):
    async def scan_device(self, ip, **kwargs):
        return Device(ip, alive=True)

    monkeypatch.setattr(NetworkScanner, "scan_device", scan_device)
    out = tmp_path / "scan.jsonl"
    result = runner.invoke(cli.app, ["scan", "10.0.0.1", "-q", "-o", str(out)])
    assert result.exit_code == 0
    assert json.loads(out.read_text())["format"] == "hostcensus-report"


@pytest.mark.parametrize("drop", ["10.0.0.1", "10.0.0.2"])
def test_stream_missing_a_device_line_is_refused(drop):
    handle = io.StringIO()
    writer = StreamWriter(handle, "10.0.0.0/30", (), timeout=1.0, backend="asyncio")
    writer.add(Device("10.0.0.1", alive=True))
    writer.add(Device("10.0.0.2", errors=["Error checking port 22: failed"]))
    writer.finish(complete=True)
    text = handle.getvalue()
    assert len(stream_document(text)["devices"]) == 2

    lines = [line for line in text.splitlines(keepends=True) if f'"{drop}"' not in line]
    with pytest.raises(ValueError, match="do not match"):
        stream_document("".join(lines))


def test_jsonl_to_stdout_refuses_a_snapshot_it_would_not_write(tmp_path):
    snapshot = tmp_path / "s.json"
    args = ["scan", "127.0.0.1", "-f", "jsonl", "--save-snapshot", str(snapshot)]
    result = runner.invoke(cli.app, args)
    assert result.exit_code == 2
    assert "cannot be combined" in result.stderr


def test_reformatted_stream_is_refused(tmp_path):
    path = tmp_path / "s.json"
    document = {"format": "hostcensus-stream", "version": 1, "services": [], "devices": []}
    path.write_text(json.dumps(document, indent=2))
    with pytest.raises(SnapshotError, match="one JSON object per line"):
        load_inventory(path)


def test_text_after_the_summary_is_refused_with_or_without_a_newline():
    handle = io.StringIO()
    StreamWriter(handle, "10.0.0.0/30", (), timeout=1.0, backend="asyncio").finish(complete=True)
    for tail in ('{"type": "dev', '{"type": "dev\n'):
        with pytest.raises(ValueError):
            stream_document(handle.getvalue() + tail)


async def test_a_stalled_loop_does_not_end_in_a_burst():
    limiter = scanner.RateLimiter(20)
    starts = []

    async def start():
        await limiter.wait()
        starts.append(time.monotonic())

    async with asyncio.TaskGroup() as tg:
        for _ in range(5):
            tg.create_task(start())
        await asyncio.sleep(0.01)
        time.sleep(0.2)
    gaps = [b - a for a, b in itertools.pairwise(starts)]
    assert min(gaps) > 0.03


async def test_the_rate_limit_covers_a_single_host(monkeypatch):
    async def probe(host, port, ctx):
        return scanner.ProbeResult("closed")

    monkeypatch.setitem(scanner.PROBES, "tcp", (probe, "tcp"))
    services = [scanner.ServiceSpec(f"tcp-{p}", p) for p in (1, 2, 3)]
    engine = NetworkScanner(services=services, max_rate=20, reverse_dns=False)
    began = time.monotonic()
    await engine.scan_device("127.0.0.1")
    assert time.monotonic() - began >= 0.09


async def test_a_blocked_reader_does_not_stop_the_deadline(monkeypatch):
    fake_scan(monkeypatch)
    released = threading.Event()
    written, stopped = [], []

    def emit(device):
        released.wait(5)
        written.append(device.ip)

    async def watch():
        await asyncio.sleep(0.4)
        stopped.append(len(written))
        released.set()

    engine = NetworkScanner(services=SSH, deadline=0.2)
    watcher = asyncio.create_task(watch())
    with pytest.raises(ScanDeadlineError):
        await engine.stream_network("10.0.0.0/20", emit)
    await watcher
    # The loop kept running while the reader was stuck, and no finished host was lost.
    assert stopped == [0]
    assert written
    assert len(written) == len(set(written))


STUCK_READER = """
import asyncio
from hostcensus import cli
from hostcensus.models import Device
from hostcensus.scanner import NetworkScanner

async def scan_device(self, ip, **kwargs):
    await asyncio.sleep(0)
    return Device(ip, alive=True)

NetworkScanner.scan_device = scan_device
cli.app(["scan", "10.0.0.0/16", "-q", "-f", "jsonl"])
"""


def test_ctrl_c_ends_a_scan_whose_reader_is_stuck():
    process = subprocess.Popen(
        [sys.executable, "-c", STUCK_READER], stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    try:
        assert process.stdout.readline().startswith(b'{"type":"scan"')
        time.sleep(1)  # the pipe fills, because nothing reads the rest
        process.send_signal(signal.SIGINT)
        assert process.wait(timeout=10) == 130
    finally:
        process.kill()
        process.communicate()


async def test_finished_hosts_are_kept_when_a_later_sweep_fails(monkeypatch):
    fake_scan(monkeypatch)
    sweeps = []

    async def sweep(hosts, network, prefix=None):
        sweeps.append(network)
        if len(sweeps) == 2:
            raise BackendUnavailableError("nmap failed")
        return set(hosts)

    monkeypatch.setattr(scanner, "_nmap_executable", lambda: "nmap")
    monkeypatch.setattr(scanner, "nmap_sweep", sweep)
    written = []

    def emit(device):
        if device.ip == "10.0.255.255":
            time.sleep(0.3)  # still being written when the scan fails
        written.append(device.ip)

    engine = NetworkScanner(services=SSH, backend="nmap", max_hosts=2**17)
    with pytest.raises(BackendUnavailableError):
        await engine.stream_network("10.0.0.0/15", emit)
    assert len(written) == 2**16 - 1


async def test_a_failed_write_stops_before_the_next_sweep(monkeypatch):
    fake_scan(monkeypatch)
    sweeps = []

    async def sweep(hosts, network, prefix=None):
        sweeps.append(network)
        return set(hosts)

    def emit(device):
        if device.ip == "10.0.255.255":
            raise OSError(28, "No space left on device")

    monkeypatch.setattr(scanner, "_nmap_executable", lambda: "nmap")
    monkeypatch.setattr(scanner, "nmap_sweep", sweep)
    engine = NetworkScanner(services=SSH, backend="nmap", max_hosts=2**17)
    with pytest.raises(OSError, match="No space left"):
        await engine.stream_network("10.0.0.0/15", emit)
    assert len(sweeps) == 1


async def test_hosts_are_not_lost_when_no_thread_can_start(monkeypatch):
    fake_scan(monkeypatch)
    real, calls = scanner._in_daemon_thread, []

    def limited(call):
        calls.append(call)
        if len(calls) == 2:
            raise RuntimeError("can't start new thread")
        return real(call)

    monkeypatch.setattr(scanner, "_in_daemon_thread", limited)
    engine = NetworkScanner(services=SSH)
    # Raised by the scan's workers as a group, or by the final flush as itself.
    with pytest.raises((RuntimeError, ExceptionGroup)):
        await engine.stream_network("10.0.0.0/20", lambda device: None)


async def test_a_slow_last_write_does_not_make_a_swept_scan_incomplete(monkeypatch):
    fake_scan(monkeypatch)

    async def sweep(hosts, network, prefix=None):
        return set(hosts)

    monkeypatch.setattr(scanner, "_nmap_executable", lambda: "nmap")
    monkeypatch.setattr(scanner, "nmap_sweep", sweep)
    engine = NetworkScanner(services=SSH, backend="nmap", deadline=0.3)
    assert await engine.stream_network("10.0.0.0/29", lambda device: time.sleep(0.1)) == 6


@pytest.mark.parametrize("to_file", [True, False])
def test_ctrl_c_exits_130_and_keeps_written_lines(tmp_path, monkeypatch, to_file):
    async def interrupted(self, network, emit, progress=None):
        emit(Device("10.0.0.1", alive=True))
        raise KeyboardInterrupt

    def leave(code):
        raise SystemExit(code)

    monkeypatch.setattr(NetworkScanner, "stream_network", interrupted)
    monkeypatch.setattr(cli.os, "_exit", leave)
    path = tmp_path / "scan.jsonl"
    args = ["scan", "10.0.0.0/30", "-q", "-f", "jsonl"] + (["-o", str(path)] if to_file else [])
    result = runner.invoke(cli.app, args)
    assert result.exit_code == 130
    lines = (path.read_text() if to_file else result.stdout).splitlines()
    assert json.loads(lines[1])["ip"] == "10.0.0.1"
