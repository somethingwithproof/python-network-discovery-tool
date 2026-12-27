# SPDX-FileCopyrightText: 2026 Thomas Vincent <thomasvincent@gmail.com>
# SPDX-License-Identifier: MIT

import json
from datetime import UTC, datetime, timedelta

import pytest
from conftest import validator
from typer.testing import CliRunner

from hostcensus import cli
from hostcensus.certs import check_certificates, parse_window
from hostcensus.config import DEFAULT_SERVICES, select_services
from hostcensus.models import Device, Service
from hostcensus.output import save_json

runner = CliRunner()
NOW = datetime(2027, 1, 1, tzinfo=UTC)
HTTPS = select_services(DEFAULT_SERVICES, "https", None)


def cert(days, now=NOW, **extra):
    return {
        "cert_verified": True,
        "cert_not_after": (now + timedelta(days=days)).isoformat(),
        "cert_subject": "CN=web",
        **extra,
    }


def device(ip, details=None, *, state="open", alive=True, port=443, name="https"):
    services = [Service(name, port, "tcp", state, "", details or {})]
    return Device(ip, alive=alive, services=services, errors=[] if alive else ["failed"])


def check(*devices, days=30, **kwargs):
    from dataclasses import asdict

    return check_certificates([asdict(d) for d in devices], "x", days, now=NOW, **kwargs)


def test_problems_are_classified_and_sorted_by_expiry():
    report = check(
        device("10.0.0.1", cert(90)),
        device("10.0.0.2", cert(29)),
        device("10.0.0.3", cert(-1)),
        device("10.0.0.4", cert(90, cert_self_signed=True)),
        device(
            "10.0.0.5", {"cert_verified": False, "cert_verify_error": "certificate has expired"}
        ),
        device("10.0.0.6", {"cert_verified": False, "cert_verify_error": "self-signed"}),
        device("10.0.0.7", cert(30)),
    )
    assert [(f.ip[-1], f.problem) for f in report.findings] == [
        ("5", "expired"),
        ("6", "unverified"),
        ("3", "expired"),
        ("2", "expiring"),
        ("7", "expiring"),
        ("4", "self-signed"),
    ]
    assert report.checked == 7
    assert not report.clear


def test_unobserved_https_is_unconfirmed_not_healthy():
    report = check(
        device("10.0.0.1", state="unknown", alive=False),
        device("10.0.0.2", {"tls_error": "timed out"}),
        device("10.0.0.3", {"cert_verified": True, "cert_error": "bad DER"}),
        device("10.0.0.4", state="unknown", port=8443, name="admin"),
        device("10.0.0.5", state="unknown", port=22, name="ssh"),
        device("10.0.0.6", state="closed"),
        https_ports={443, 8443},
    )
    assert [(f.ip[-1], f.reason) for f in report.unconfirmed] == [
        ("1", "probe failed"),
        ("2", "timed out"),
        ("3", "bad DER"),
        ("4", "probe failed"),
    ]
    assert (report.checked, report.findings, report.clear) == (0, [], False)


@pytest.mark.parametrize(
    "devices",
    [
        ["x"],
        [{"ip": "bad ip"}],
        [{"ip": "10.0.0.1", "services": ["x"]}],
        [{"ip": "10.0.0.1", "services": [{"port": "443", "details": {"tls_error": "x"}}]}],
        [
            {
                "ip": "10.0.0.1",
                "services": [
                    {
                        "port": 443,
                        "details": {"cert_verified": True, "cert_not_after": "2027-01-01T00:00:00"},
                    }
                ],
            }
        ],
    ],
)
def test_malformed_devices_are_rejected(devices):
    with pytest.raises(ValueError):
        check_certificates(devices, "x", 30)


@pytest.mark.parametrize("text", ["30", "d", "-1d", "1w", "", "999999d"])
def test_bad_windows_are_rejected(text):
    with pytest.raises(ValueError, match="30d"):
        parse_window(text)


def write_report(tmp_path, *devices):
    path = tmp_path / "report.json"
    save_json(list(devices), path, network="10.0.0.0/24", services=HTTPS, timeout=1.0)
    return str(path)


def test_cli_reads_a_report_including_hosts_that_never_answered(tmp_path):
    soon = cert(5, datetime.now(UTC), cert_subject="CN=[red]x")
    path = write_report(
        tmp_path, device("10.0.0.1", soon), device("10.0.0.2", state="unknown", alive=False)
    )
    result = runner.invoke(cli.app, ["certs", path, "-f", "json"])
    assert result.exit_code == 3
    document = json.loads(result.stdout)
    validator("certs").validate(document)
    assert [f["problem"] for f in document["findings"]] == ["expiring"]
    assert [f["ip"] for f in document["unconfirmed"]] == ["10.0.0.2"]

    table = runner.invoke(cli.app, ["certs", path])
    assert table.exit_code == 3
    assert "CN=[red]x" in table.stdout


def test_cli_exits_0_when_nothing_needs_attention(tmp_path):
    path = write_report(tmp_path, device("10.0.0.1", cert(60, datetime.now(UTC))))
    result = runner.invoke(cli.app, ["certs", path])
    assert result.exit_code == 0
    assert "1 certificates checked" in result.stdout
    assert runner.invoke(cli.app, ["certs", path, "--within", "61d"]).exit_code == 3


def test_a_scan_without_certificates_is_not_called_healthy(tmp_path):
    silent = write_report(tmp_path, device("10.0.0.1", state="filtered"))
    result = runner.invoke(cli.app, ["certs", silent])
    assert result.exit_code == 0
    assert "No HTTPS certificates" in result.stdout

    path = tmp_path / "ssh.json"
    ssh = select_services(DEFAULT_SERVICES, "ssh", None)
    save_json([Device("10.0.0.1", alive=True)], path, network="10.0.0.1", services=ssh)
    result = runner.invoke(cli.app, ["certs", str(path)])
    assert result.exit_code == 2
    assert "did not check HTTPS" in result.stderr


def test_cli_reads_history(tmp_path, monkeypatch):
    found = [device("10.0.0.1", cert(60, datetime.now(UTC)))]

    async def scan_network(self, network, progress=None):
        return found

    monkeypatch.setattr(cli.NetworkScanner, "scan_network", scan_network)
    db = str(tmp_path / "h.sqlite3")
    scan = ["scan", "10.0.0.1", "--services", "https", "-q", "--history", db]
    assert runner.invoke(cli.app, scan).exit_code == 0
    found[0] = device("10.0.0.1", cert(1, datetime.now(UTC)))
    assert runner.invoke(cli.app, scan).exit_code == 0

    assert runner.invoke(cli.app, ["certs", "--history", db]).exit_code == 3
    assert runner.invoke(cli.app, ["certs", "--history", db, "--scan", "1"]).exit_code == 0
    assert runner.invoke(cli.app, ["certs", "--history", db, "--scan", "9"]).exit_code == 2


def test_cli_rejects_bad_usage(tmp_path):
    path = write_report(tmp_path)
    for args in ([], [path, "--history", "h"], [path, "--scan", "1"], [path, "--within", "x"]):
        assert runner.invoke(cli.app, ["certs", *args]).exit_code == 2
    missing = runner.invoke(cli.app, ["certs", "--history", str(tmp_path / "none.sqlite3")])
    assert missing.exit_code == 2
