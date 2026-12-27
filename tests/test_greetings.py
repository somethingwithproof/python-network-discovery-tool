# SPDX-FileCopyrightText: 2026 Thomas Vincent <thomasvincent@gmail.com>
# SPDX-License-Identifier: MIT

import asyncio

import pytest
from conftest import closed_port
from hypothesis import given
from hypothesis import strategies as st

from hostcensus import probes
from hostcensus.config import DEFAULT_SERVICES, select_services
from hostcensus.probes import ProbeContext

CTX = ProbeContext(timeout=0.3)


@pytest.mark.parametrize(
    ("line", "details"),
    [
        (b"220 mx.example ESMTP Postfix\r\n", {"host": "mx.example", "software": "ESMTP Postfix"}),
        (
            b"220 mx.example ESMTP Sendmail 8.17.1/8.17.1; Sat, 26 Dec 2026 10:00:01 GMT\r\n",
            {"host": "mx.example", "software": "ESMTP Sendmail 8.17.1/8.17.1"},
        ),
        (
            b"220 mx.example ESMTP 5b1f17b1804b1-43a2c5si1234567 - gsmtp\r\n",
            {"host": "mx.example", "software": "ESMTP - gsmtp"},
        ),
        (b"220-mx.example Exim 4.98\r\n", {"host": "mx.example", "software": "Exim 4.98"}),
        (b"220 mx.example\r\n", {"host": "mx.example", "software": ""}),
        (b"220\r\n", {}),
        (b"554 no service\r\n", {}),
        (b"", {}),
    ],
)
def test_smtp_greeting(line, details):
    found = probes.parse_smtp_greeting(line)
    assert found.pop("banner", None) == (line.decode().strip() if details else None)
    assert found == details


@pytest.mark.parametrize(
    ("line", "protocol", "software"),
    [
        (b"SSH-2.0-OpenSSH_10.0\r\n", "ssh", "OpenSSH_10.0"),
        (b"SSH-2.0-OpenSSH_for_Windows_9.5\r\n", "ssh", "OpenSSH_for_Windows_9.5"),
        (b"220 mx.example ESMTP Postfix\r\n", "smtp", "ESMTP Postfix"),
        (b"220 (vsFTPd 3.0.5)\r\n", "ftp", "(vsFTPd 3.0.5)"),
        (b"220 ProFTPD Server ready\r\n", "ftp", "ProFTPD Server ready"),
        (b"+OK Dovecot ready.\r\n", "pop3", "Dovecot ready."),
        (b"+OK POP3 ready <1896.697170952@host>\r\n", "pop3", "POP3 ready"),
        (b"* OK [CAPABILITY IMAP4rev1] Dovecot ready.\r\n", "imap", "Dovecot ready."),
        (
            b"* OK [ID] mail.example Cyrus IMAP v2.3.16-Fedora-RPM-2.3.16-6.el6_2.5 ready\r\n",
            "imap",
            "mail.example Cyrus IMAP v2.3.16-Fedora-RPM-2.3.16-6.el6_2.5 ready",
        ),
        (
            b"220 mx ESMTP MailEnable 10.2; ready at 12/26/26 10:00:00\r\n",
            "smtp",
            "ESMTP MailEnable 10.2; ready at",
        ),
        (b"+OK ready at Sat Dec 26 10:00:00 2026\r\n", "pop3", "ready at"),
        (b"hello\r\n", None, None),
    ],
)
def test_greeting_names_the_protocol(line, protocol, software):
    details = probes.parse_greeting(line)
    assert (details.get("protocol"), details.get("software")) == (protocol, software)
    assert details["banner"] == line.decode().strip()


@given(st.binary(max_size=5000))
def test_greetings_are_bounded_and_printable(data):
    for details in (probes.parse_greeting(data), probes.parse_smtp_greeting(data)):
        for value in details.values():
            assert len(value) <= probes.MAX_TEXT
            assert value.isprintable()


async def test_smtp_probe_sends_nothing(tcp_server):
    received = bytearray()

    async def handle(reader, writer):
        writer.write(b"220 mx.example ESMTP Postfix\r\n")
        received.extend(await reader.read())
        writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    async with server:
        port = server.sockets[0].getsockname()[1]
        result = await probes.smtp_probe("127.0.0.1", port, CTX)
        await asyncio.sleep(0.05)
    assert (result.state, result.version) == ("open", "ESMTP Postfix")
    assert received == b""


async def test_silent_and_closed_ports_match_the_ssh_probe(tcp_server):
    silent = await tcp_server(b"")
    assert "no banner" in (await probes.smtp_probe("127.0.0.1", silent, CTX)).details["error"]
    assert (await probes.banner_probe("127.0.0.1", silent, CTX)).details == {}
    for probe in (probes.smtp_probe, probes.banner_probe):
        assert (await probe("127.0.0.1", silent, CTX)).state == "open"
        assert (await probe("127.0.0.1", closed_port(), CTX)).state == "closed"


async def test_banner_probe_identifies_a_real_listener(tcp_server):
    result = await probes.banner_probe("127.0.0.1", await tcp_server(b"+OK ready\r\n"), CTX)
    assert (result.version, result.details["protocol"]) == ("ready", "pop3")


def test_optional_services_need_to_be_named():
    assert "smtp" not in {s.name for s in select_services(DEFAULT_SERVICES, None, None)}
    [smtp] = select_services(DEFAULT_SERVICES, "smtp", None)
    assert (smtp.port, smtp.probe, smtp.protocol) == (25, "smtp", "tcp")


def test_banners_change_only_plain_tcp_checks():
    selected = select_services(DEFAULT_SERVICES, "ssh", "8000-8001", banners=True)
    assert [s.probe for s in selected] == ["ssh", "banner", "banner"]
