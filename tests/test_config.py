# SPDX-FileCopyrightText: 2026 Thomas Vincent <thomasvincent@gmail.com>
# SPDX-License-Identifier: MIT

import pytest

from hostcensus.config import (
    CONNECT_TIMEOUT,
    DEFAULT_SERVICES,
    ConfigError,
    load_services,
    select_services,
)
from hostcensus.probes import PROBES


def test_defaults_cover_the_documented_services():
    assert [(s.name, s.port, s.protocol, s.probe) for s in DEFAULT_SERVICES] == [
        ("ssh", 22, "tcp", "ssh"),
        ("snmp", 161, "udp", "snmp"),
        ("mysql", 3306, "tcp", "mysql"),
        ("http", 80, "tcp", "http"),
        ("https", 443, "tcp", "https"),
    ]
    assert all(s.probe in PROBES for s in DEFAULT_SERVICES)
    by_name = {s.name: s.timeout for s in DEFAULT_SERVICES}
    assert by_name["ssh"] == by_name["mysql"] == by_name["http"] == CONNECT_TIMEOUT
    assert by_name["snmp"] is None
    assert by_name["https"] is None


def write(tmp_path, text):
    path = tmp_path / "hostcensus.toml"
    path.write_text(text)
    return path


def test_config_adds_and_overrides(tmp_path):
    path = write(
        tmp_path,
        """
        [services.ssh]
        port = 2222

        [services.admin-ui]
        port = 8443
        probe = "https"

        [services.snmp-alt]
        port = 1161
        probe = "snmp"
        """,
    )
    services = {s.name: s for s in load_services(path)}

    assert services["ssh"].port == 2222
    assert services["ssh"].probe == "ssh"
    assert services["ssh"].timeout == CONNECT_TIMEOUT
    assert services["admin-ui"].timeout is None
    assert (services["admin-ui"].port, services["admin-ui"].probe) == (8443, "https")
    assert services["snmp-alt"].protocol == "udp"
    assert services["mysql"].port == 3306


def test_config_without_services_table_keeps_defaults(tmp_path):
    assert load_services(write(tmp_path, "")) == DEFAULT_SERVICES


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("services = 1", "must be a table"),
        ("[services]\nweb = 80", "must be a table"),
        ("[services.web]\nport = 0", "port must be"),
        ("[services.web]\nport = true", "port must be"),
        ("[services.web]\nprobe = 'http'", "port must be"),
        ("[services.web]\nport = 80\nprobe = 'gopher'", "unknown probe"),
        ("[services.web]\nport = 80\nhost = 'x'", "unknown keys"),
        ("[services.web]\nport = 80\ntimeout = true", "timeout must be"),
        ("[services.web]\nport = 80\ntimeout = 0.01", "timeout must be"),
        ("[services.web]\nport = 80\ntimeout = 'fast'", "timeout must be"),
        ('[services."Bad Name"]\nport = 80', "invalid service name"),
        ('[services."web\\n"]\nport = 80', "invalid service name"),
        ("[services.web\nport = 80", "cannot read config"),
    ],
)
def test_config_errors(tmp_path, text, message):
    prepared_argument_0 = write(tmp_path, text)
    with pytest.raises(ConfigError, match=message):
        load_services(prepared_argument_0)


def test_missing_config_file(tmp_path):
    with pytest.raises(ConfigError, match="cannot read config"):
        load_services(tmp_path / "absent.toml")


def test_select_by_name_keeps_requested_order():
    selected = select_services(DEFAULT_SERVICES, "https, ssh", None)
    assert [s.name for s in selected] == ["https", "ssh"]


def test_ports_override_and_add():
    selected = select_services(DEFAULT_SERVICES, "ssh", "ssh=2222, 9000,")
    assert [(s.name, s.port, s.protocol, s.probe) for s in selected] == [
        ("ssh", 2222, "tcp", "ssh"),
        ("tcp-9000", 9000, "tcp", "tcp"),
    ]
    assert [s.timeout for s in selected] == [CONNECT_TIMEOUT, CONNECT_TIMEOUT]


def test_service_timeout_overrides_the_connect_default(tmp_path):
    path = write(tmp_path, "[services.ssh]\nport = 22\ntimeout = 1.5\n")
    services = {s.name: s for s in load_services(path)}
    assert services["ssh"].timeout == 1.5


def test_no_selection_returns_everything():
    assert select_services(DEFAULT_SERVICES, None, None) == DEFAULT_SERVICES


@pytest.mark.parametrize(
    ("names", "ports", "message"),
    [
        ("telnet", None, "unknown service"),
        (None, "abc", "expected PORT"),
        (None, "ssh=", "expected PORT"),
        (None, "70000", "port must be"),
        (None, "telnet=23", "unknown service"),
        (",", None, "no services selected"),
    ],
)
def test_selection_errors(names, ports, message):
    with pytest.raises(ConfigError, match=message):
        select_services(DEFAULT_SERVICES, names, ports)


def test_shared_port_and_protocol_is_rejected(tmp_path):
    services = load_services(write(tmp_path, '[services.alt]\nport = 22\nprobe = "tcp"\n'))
    with pytest.raises(ConfigError, match="22/tcp"):
        select_services(services, None, None)


def test_added_port_cannot_reuse_an_endpoint():
    with pytest.raises(ConfigError, match="22/tcp"):
        select_services(DEFAULT_SERVICES, None, "22")


def test_too_many_services_from_config(tmp_path):
    text = "".join(f"[services.s{i}]\nport = {1000 + i}\n" for i in range(70))
    prepared_argument_0 = write(tmp_path, text)
    with pytest.raises(ConfigError, match="max 64"):
        load_services(prepared_argument_0)


@pytest.mark.parametrize("name", ["smtp", "banner"])
def test_new_probe_names_do_not_change_existing_services(tmp_path, name):
    plain = load_services(write(tmp_path, f"[services.{name}]\nport = 2525\n"))
    assert plain[-1].probe == "tcp"
    chosen = load_services(write(tmp_path, f'[services.{name}]\nport = 2525\nprobe = "smtp"\n'))
    assert chosen[-1].probe == "smtp"
