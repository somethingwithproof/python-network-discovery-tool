# SPDX-FileCopyrightText: 2026 Thomas Vincent <thomasvincent@gmail.com>
# SPDX-License-Identifier: MIT

"""Port ranges, several targets, host discovery and retries."""

import asyncio
import errno
import json

import pytest
from conftest import closed_port, validator
from test_scanner import FakeNmap
from typer.testing import CliRunner

from hostcensus import cli, scanner
from hostcensus.config import COMMON_PORTS, DEFAULT_SERVICES, ConfigError, select_services
from hostcensus.models import Device
from hostcensus.scan_settings import RecordedSettings, setting_warnings
from hostcensus.scanner import HOST_DOWN, NetworkScanner, ProbeResult
from hostcensus.targets import TargetSet, expand_targets, read_targets

SSH = DEFAULT_SERVICES[:1]
runner = CliRunner()


# --- ports -----------------------------------------------------------------


def test_a_range_adds_connect_checks_and_keeps_known_probes():
    selected = {s.name: s for s in select_services(DEFAULT_SERVICES, "ssh,snmp", "20-23,161")}

    assert list(selected) == ["ssh", "snmp", "tcp-20", "tcp-21", "tcp-23", "tcp-161"]
    assert selected["ssh"].probe == "ssh"
    assert selected["tcp-161"].protocol == "tcp"


def test_a_range_does_not_replace_a_service_with_a_generated_name():
    named = (scanner.ServiceSpec("tcp-80", 8080, "tcp", "http"),)
    with pytest.raises(ConfigError, match="tcp-80 already uses port 8080"):
        select_services(named, None, "80-81")


def test_every_tcp_port_can_be_selected():
    assert len(select_services(DEFAULT_SERVICES, "ssh", "1-65535")) == 65535


def test_common_ports_are_unique_and_sorted():
    assert list(COMMON_PORTS) == sorted(set(COMMON_PORTS))
    selected = select_services(DEFAULT_SERVICES, None, "common")
    assert set(COMMON_PORTS) <= {s.port for s in selected if s.protocol == "tcp"}


@pytest.mark.parametrize("ports", ["9-1", "0-5", "1-70000", "1-", "-5", "1-2-3", "a-b", "Common"])
def test_bad_ranges_are_rejected(ports):
    with pytest.raises(ConfigError, match="--ports"):
        select_services(DEFAULT_SERVICES, None, ports)


# --- several targets -------------------------------------------------------


def test_overlapping_targets_are_scanned_once_in_order():
    assert expand_targets("10.0.0.4/30, 10.0.0.1,10.0.0.5, ::1,10.0.0.0/30") == [
        "10.0.0.1",
        "10.0.0.2",
        "10.0.0.5",
        "10.0.0.6",
        "::1",
    ]


def test_the_host_limit_covers_all_targets_together():
    with pytest.raises(ValueError, match="too large: 512 addresses"):
        TargetSet.parse("10.0.0.0/24,10.0.1.0/24", 511)


def test_repeated_targets_count_once_towards_the_limit():
    assert len(TargetSet.parse("10.0.0.0/24,10.0.0.0/24,10.0.0.128/25", 256)) == 254


@pytest.mark.parametrize(
    ("network", "message"),
    [
        ("10.0.0.1,", "empty target"),
        ("10.0.0.1,web.example", "hostname"),
        ("10.0.0.0/24,bad/24", "Invalid network format"),
    ],
)
def test_bad_target_lists_are_rejected(network, message):
    with pytest.raises(ValueError, match=message):
        expand_targets(network)


def test_targets_file_ignores_comments_and_blank_lines(tmp_path):
    path = tmp_path / "targets.txt"
    path.write_text("# office\n10.0.0.0/30\n\n10.0.0.9  # printer\r\n")
    assert read_targets(path) == ["10.0.0.0/30", "10.0.0.9"]

    path.write_text("# nothing\n")
    with pytest.raises(ValueError, match="lists no targets"):
        read_targets(path)
    path.write_bytes(b"#" * (2**20 + 1))
    with pytest.raises(ValueError, match="larger than"):
        read_targets(path)


async def test_nmap_runs_once_per_ip_version(tmp_path, monkeypatch):
    nmap = FakeNmap(tmp_path, monkeypatch)
    nmap.up([])
    found = await NetworkScanner(backend="nmap", services=SSH).scan_network("10.0.0.1,::1")
    assert [device.ip for device in found] == ["10.0.0.1", "::1"]

    assert [("-6" in call, call[-1]) for call in nmap.calls] == [
        (False, "10.0.0.1"),
        (True, "::1"),
    ]


def test_cli_combines_arguments_and_file(tmp_path, monkeypatch):
    async def scan_device(self, ip, **kwargs):
        return Device(ip, alive=True)

    monkeypatch.setattr(NetworkScanner, "scan_device", scan_device)
    path = tmp_path / "targets.txt"
    path.write_text("10.0.0.9\n")
    args = ["scan", "10.0.0.1", "10.0.0.2", "--targets-file", str(path), "-f", "json"]
    result = runner.invoke(cli.app, args)

    assert result.exit_code == 0, result.output
    report = json.loads(result.stdout)
    validator("report").validate(report)
    assert report["target"] == "10.0.0.1, 10.0.0.2, 10.0.0.9"
    assert [d["ip"] for d in report["devices"]] == ["10.0.0.1", "10.0.0.2", "10.0.0.9"]


def test_the_report_must_not_replace_the_targets_file(tmp_path):
    path = tmp_path / "targets.txt"
    path.write_text("127.0.0.1\n")
    result = runner.invoke(cli.app, ["scan", "--targets-file", str(path), "-o", str(path)])
    assert result.exit_code == 2
    assert path.read_text() == "127.0.0.1\n"


@pytest.mark.parametrize("command", ["scan", "preflight"])
def test_an_empty_target_does_not_fall_back_to_the_profile(tmp_path, command):
    config = tmp_path / "p.toml"
    config.write_text('[profiles.lab]\nnetwork = "127.0.0.0/30"\n')
    result = runner.invoke(cli.app, [command, "", "--profile", "lab", "--config", str(config)])
    assert result.exit_code == 2


def test_preflight_takes_scan_options_and_finds_the_same_conflicts(tmp_path, monkeypatch):
    options = ["--discover", "--retries", "1", "--timeout", "2", "--no-dns", "-f", "jsonl"]
    args = ["preflight", "10.0.0.0/12", "--max-hosts", "1048576", *options]
    assert runner.invoke(cli.app, [*args, "--services", "ssh"]).exit_code == 0

    config = tmp_path / "p.toml"
    config.write_text(
        '[profiles.lab]\nnetwork = "10.0.0.0/30"\nbackend = "nmap"\ndiscover = true\n'
    )
    result = runner.invoke(cli.app, ["preflight", "--profile", "lab", "--config", str(config)])
    assert result.exit_code == 2
    assert "already discovers hosts" in result.stderr


@pytest.mark.parametrize("option", ["--timeout", "--max-rate"])
@pytest.mark.parametrize("command", ["scan", "preflight"])
def test_infinite_limits_are_refused_before_scanning(command, option):
    result = runner.invoke(cli.app, [command, "127.0.0.1", option, "inf"])
    assert result.exit_code == 2


def test_missing_targets_file_exits_2(tmp_path):
    result = runner.invoke(cli.app, ["scan", "--targets-file", str(tmp_path / "none")])
    assert result.exit_code == 2
    assert "cannot read" in result.stderr


def test_every_listed_target_must_be_inside_the_profile(tmp_path):
    config = tmp_path / "p.toml"
    config.write_text('[profiles.lab]\nnetwork = "10.0.0.0/24"\n')
    args = ["preflight", "--profile", "lab", "--config", str(config), "10.0.0.1"]
    assert runner.invoke(cli.app, args).exit_code == 0
    outside = runner.invoke(cli.app, [*args, "10.0.1.1"])
    assert outside.exit_code == 2
    assert "contained in the profile network" in outside.stderr


# --- discovery and retries -------------------------------------------------


def stub(monkeypatch, connect, probe=None):
    async def state(host, port, ctx):
        return ProbeResult("filtered")

    monkeypatch.setattr(scanner, "tcp_state", connect)
    monkeypatch.setitem(scanner.PROBES, "ssh", (probe or state, "tcp"))


async def test_discover_probes_only_hosts_that_answer(monkeypatch):
    probed = []

    async def connect(host, port, timeout):
        return "closed" if (host, port) == ("127.0.0.1", 443) else "filtered"

    async def probe(host, port, ctx):
        probed.append(host)
        return ProbeResult("filtered")

    stub(monkeypatch, connect, probe)
    engine = NetworkScanner(services=SSH, discover=True, reverse_dns=False)
    up, down = await engine.scan_network("127.0.0.0/30")

    assert probed == ["127.0.0.1"]
    assert (up.alive, up.errors) == (True, [])
    assert (down.alive, down.errors, down.services) == (False, [HOST_DOWN], [])


async def test_discovery_stays_parallel_with_many_ports(monkeypatch):
    waiting = peak = 0

    async def connect(host, port, timeout):
        nonlocal waiting, peak
        waiting += 1
        peak = max(peak, waiting)
        await asyncio.sleep(0.001)
        waiting -= 1
        return "filtered"

    stub(monkeypatch, connect)
    services = [scanner.ServiceSpec(f"tcp-{p}", p) for p in range(1, 1001)]
    engine = NetworkScanner(services=services, concurrency=50, discover=True)
    await engine.scan_network("127.0.0.0/26")
    assert peak == 50


async def test_a_local_failure_during_discovery_does_not_hide_the_host(monkeypatch):
    async def connect(host, port, timeout):
        raise OSError(errno.EMFILE, "Too many open files")

    async def probe(host, port, ctx):
        return ProbeResult("open")

    stub(monkeypatch, connect, probe)
    [device] = await NetworkScanner(services=SSH, discover=True, reverse_dns=False).scan_network(
        "127.0.0.1"
    )
    assert device.ssh


async def test_a_local_failure_everywhere_does_not_make_a_host_up(monkeypatch):
    async def connect(host, port, timeout):
        raise PermissionError(errno.EPERM, "Operation not permitted")

    async def probe(host, port, ctx):
        raise PermissionError(errno.EPERM, "Operation not permitted")

    stub(monkeypatch, connect, probe)
    engine = NetworkScanner(services=SSH, discover=True, reverse_dns=False)
    [device] = await engine.scan_network("127.0.0.1")
    assert not device.alive
    assert device.services[0].state == "unknown"
    assert "not permitted" in device.errors[0]


async def test_discovery_retries_silent_hosts_within_the_rate(monkeypatch):
    calls = []

    async def connect(host, port, timeout):
        calls.append(port)
        return "closed" if len(calls) > len(scanner.DISCOVERY_PORTS) else "filtered"

    waits = 0
    wait = scanner.RateLimiter.wait

    async def counted(self):
        nonlocal waits
        waits += 1
        await wait(self)

    monkeypatch.setattr(scanner.RateLimiter, "wait", counted)
    stub(monkeypatch, connect)
    engine = NetworkScanner(
        services=SSH, discover=True, retries=1, max_rate=10_000, reverse_dns=False
    )
    [device] = await engine.scan_network("127.0.0.1")
    assert device.alive
    assert len(calls) == 2 * len(scanner.DISCOVERY_PORTS)
    # Two rounds of discovery, then the silent service twice.
    assert waits == len(calls) + 2


async def test_discover_limits_hosts_whose_services_are_queued(monkeypatch):
    queued = peak = 0
    probe_service = NetworkScanner._probe

    async def tracked(self, *args):
        nonlocal queued, peak
        queued += 1
        peak = max(peak, queued)
        try:
            return await probe_service(self, *args)
        finally:
            queued -= 1

    async def connect(host, port, timeout):
        return "closed"

    async def probe(host, port, ctx):
        await asyncio.sleep(0)
        return ProbeResult("closed")

    monkeypatch.setattr(NetworkScanner, "_probe", tracked)
    monkeypatch.setitem(scanner.PROBES, "tcp", (probe, "tcp"))
    stub(monkeypatch, connect)
    services = [scanner.ServiceSpec(f"tcp-{p}", p) for p in range(1, 101)]
    engine = NetworkScanner(services=services, concurrency=50, discover=True, reverse_dns=False)
    await engine.scan_network("127.0.0.0/26")
    assert peak <= scanner.QUEUE_DEPTH * 50


async def test_discover_works_over_real_sockets():
    # Loopback refuses the discovery ports or answers them, so the host is up.
    service = [scanner.ServiceSpec("tcp-x", closed_port())]
    [device] = await NetworkScanner(
        services=service, discover=True, reverse_dns=False
    ).scan_network("127.0.0.1")
    assert device.alive
    assert device.services[0].state == "closed"


async def test_retries_repeat_only_silent_probes(monkeypatch):
    calls = {}

    async def probe(host, port, ctx):
        calls[host] = calls.get(host, 0) + 1
        if host == "127.0.0.1":
            return ProbeResult("closed")
        return ProbeResult("open" if calls[host] == 3 else "filtered")

    monkeypatch.setitem(scanner.PROBES, "ssh", (probe, "tcp"))
    engine = NetworkScanner(services=SSH, retries=2, reverse_dns=False)
    first, second = await engine.scan_network("127.0.0.0/30")

    assert calls == {"127.0.0.1": 1, "127.0.0.2": 3}
    assert (first.services[0].state, second.services[0].state) == ("closed", "open")


async def test_one_slow_probe_does_not_leave_slots_idle(monkeypatch):
    active = peak = 0

    async def probe(host, port, ctx):
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        await asyncio.sleep(0.05 if port == 1 else 0)
        active -= 1
        return ProbeResult("closed")

    monkeypatch.setitem(scanner.PROBES, "tcp", (probe, "tcp"))
    services = [scanner.ServiceSpec(f"tcp-{p}", p) for p in range(1, 5)]
    engine = NetworkScanner(services=services, concurrency=8, reverse_dns=False)
    await engine.scan_network("127.0.0.0/27")
    # Two workers (8 // 4) could never have more than two slow probes in flight.
    assert peak == 8


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [({"retries": -1}, "retries"), ({"retries": 11}, "retries")],
)
def test_bad_retry_counts_are_rejected(kwargs, message):
    with pytest.raises(ValueError, match=message):
        NetworkScanner(**kwargs)


def test_discover_with_nmap_exits_2(tmp_path, monkeypatch):
    FakeNmap(tmp_path, monkeypatch)
    monkeypatch.setattr("hostcensus.preflight.nmap_version", lambda path: "Nmap version 7.98")
    result = runner.invoke(cli.app, ["scan", "10.0.0.1", "--backend", "nmap", "--discover"])
    assert result.exit_code == 2
    assert "already discovers hosts" in result.stderr


def test_reports_record_discovery_and_comparisons_warn(monkeypatch):
    async def scan_device(self, ip, **kwargs):
        return Device(ip, alive=True)

    monkeypatch.setattr(NetworkScanner, "scan_device", scan_device)
    for args, expected in ((["--discover"], True), ([], None)):
        result = runner.invoke(cli.app, ["scan", "10.0.0.1", "-f", "json", *args])
        report = json.loads(result.stdout)
        validator("report").validate(report)
        assert report.get("discover") is expected

    assert setting_warnings(RecordedSettings(), RecordedSettings()) == []
    [warning] = setting_warnings(RecordedSettings(), RecordedSettings(discover=True))
    assert "--discover" in warning


@pytest.mark.parametrize("setting", ["retries = 11", "retries = true", "discover = 1"])
def test_bad_profile_values_are_rejected(tmp_path, setting):
    config = tmp_path / "p.toml"
    config.write_text(f'[profiles.x]\nnetwork = "10.0.0.0/30"\n{setting}\n')
    assert runner.invoke(cli.app, ["profiles", "--config", str(config)]).exit_code == 2
