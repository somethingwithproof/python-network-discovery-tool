# SPDX-FileCopyrightText: 2026 Thomas Vincent <thomasvincent@gmail.com>
# SPDX-License-Identifier: MIT

"""SNMP system MIB queries, offline.

``snmp_system`` is driven through pysnmp against a loopback SNMPv2c agent that
answers GET requests for sysDescr, sysObjectID and sysName. Nothing leaves
127.0.0.1 and no SNMP daemon is needed.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import pytest
from conftest import fixture_bytes
from pysnmp.hlapi.v3arch import asyncio as hlapi

from hostcensus import probes
from hostcensus.probes import ProbeContext, SnmpCredentials

INTEGER = 0x02
OCTET_STRING = 0x04
OBJECT_IDENTIFIER = 0x06
SEQUENCE = 0x30
NO_SUCH_OBJECT = 0x80
GET_REQUEST = 0xA0
GET_RESPONSE = 0xA2
SNMP_V2C = 1

EXPECTED_SYSTEM = {
    "sys_descr": "Linux lab 6.8.0 x86_64",
    "sys_object_id": "1.3.6.1.4.1.8072.3.2.10",
    "sys_name": "lab",
}


# --- A tiny SNMPv2c responder ------------------------------------------------


def _length(size: int) -> bytes:
    if size < 0x80:
        return bytes([size])
    body = size.to_bytes((size.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(body)]) + body


def _tlv(tag: int, value: bytes) -> bytes:
    return bytes([tag]) + _length(len(value)) + value


def _integer(value: int) -> bytes:
    body = value.to_bytes(max(1, (value.bit_length() + 8) // 8), "big", signed=True)
    while len(body) > 1 and body[0] == 0 and not body[1] & 0x80:
        body = body[1:]
    return _tlv(INTEGER, body)


def _object_identifier(dotted: str) -> bytes:
    arcs = [int(arc) for arc in dotted.split(".")]
    out = bytearray([40 * arcs[0] + arcs[1]])
    for arc in arcs[2:]:
        chunk = bytearray([arc & 0x7F])
        arc >>= 7
        while arc:
            chunk.insert(0, 0x80 | (arc & 0x7F))
            arc >>= 7
        out += chunk
    return _tlv(OBJECT_IDENTIFIER, bytes(out))


def _value(tag: int, value: object) -> bytes:
    if tag == OCTET_STRING:
        assert isinstance(value, bytes)
        return _tlv(tag, value)
    if tag == OBJECT_IDENTIFIER:
        assert isinstance(value, str)
        return _object_identifier(value)
    if tag == NO_SUCH_OBJECT:
        return _tlv(tag, b"")
    raise ValueError(f"unsupported value tag {tag:#x}")


def _read_tlv(data: bytes, offset: int) -> tuple[int, bytes, int]:
    tag = data[offset]
    length = data[offset + 1]
    offset += 2
    if length & 0x80:
        width = length & 0x7F
        if width == 0 or width > 4:
            raise ValueError("unsupported BER length")
        length = int.from_bytes(data[offset : offset + width], "big")
        offset += width
    end = offset + length
    if end > len(data):
        raise ValueError("truncated BER value")
    return tag, data[offset:end], end


def _decode_integer(value: bytes) -> int:
    return int.from_bytes(value, "big", signed=True)


def _decode_oid(value: bytes) -> str:
    arcs = [value[0] // 40, value[0] % 40]
    acc = 0
    for byte in value[1:]:
        acc = (acc << 7) | (byte & 0x7F)
        if not byte & 0x80:
            arcs.append(acc)
            acc = 0
    return ".".join(str(arc) for arc in arcs)


@dataclass(frozen=True)
class SnmpRequest:
    version: int
    community: bytes
    pdu_type: int
    request_id: int
    oids: list[str]


def _parse_get_request(datagram: bytes) -> SnmpRequest | None:
    """Return the SNMPv2c GET in a datagram, or None for anything else (v3, garbage)."""
    try:
        tag, body, _ = _read_tlv(datagram, 0)
        if tag != SEQUENCE:
            return None
        tag, version_raw, pos = _read_tlv(body, 0)
        if tag != INTEGER or _decode_integer(version_raw) != SNMP_V2C:
            return None
        tag, community, pos = _read_tlv(body, pos)
        if tag != OCTET_STRING:
            return None
        tag, pdu, _ = _read_tlv(body, pos)
        if tag != GET_REQUEST:
            return None
        tag, request_id_raw, pos = _read_tlv(pdu, 0)
        if tag != INTEGER:
            return None
        for _ in range(2):  # error-status, error-index
            tag, _, pos = _read_tlv(pdu, pos)
            if tag != INTEGER:
                return None
        tag, varbinds, _ = _read_tlv(pdu, pos)
        if tag != SEQUENCE:
            return None
        oids: list[str] = []
        pos = 0
        while pos < len(varbinds):
            tag, varbind, pos = _read_tlv(varbinds, pos)
            if tag != SEQUENCE:
                return None
            tag, oid_raw, _ = _read_tlv(varbind, 0)
            if tag != OBJECT_IDENTIFIER:
                return None
            oids.append(_decode_oid(oid_raw))
    except (IndexError, ValueError):
        return None
    return SnmpRequest(SNMP_V2C, community, GET_REQUEST, _decode_integer(request_id_raw), oids)


DEFAULT_SYSTEM_MIB: dict[str, tuple[int, object]] = {
    "1.3.6.1.2.1.1.1.0": (OCTET_STRING, b"Linux lab 6.8.0 x86_64"),
    "1.3.6.1.2.1.1.2.0": (OBJECT_IDENTIFIER, "1.3.6.1.4.1.8072.3.2.10"),
    "1.3.6.1.2.1.1.5.0": (OCTET_STRING, b"lab"),
}


class FakeSnmpAgent(asyncio.DatagramProtocol):
    """Answer SNMPv2c GET requests for the system MIB; drop everything else.

    A v2c-only agent ignores SNMPv3 discovery messages and requests that carry
    another community, which is what makes it useful for the probe tests.
    """

    def __init__(
        self,
        *,
        community: bytes = b"public",
        values: dict[str, tuple[int, object]] | None = None,
        error_status: int = 0,
        error_index: int = 0,
    ) -> None:
        self.community = community
        self.values = DEFAULT_SYSTEM_MIB if values is None else values
        self.error_status = error_status
        self.error_index = error_index
        self.datagrams: list[bytes] = []
        self.requests: list[SnmpRequest] = []
        self.transport: asyncio.DatagramTransport | None = None

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        assert isinstance(transport, asyncio.DatagramTransport)
        self.transport = transport

    def datagram_received(self, data: bytes, addr: tuple[str | int, ...]) -> None:
        self.datagrams.append(data)
        request = _parse_get_request(data)
        if request is None or self.transport is None:
            return
        self.requests.append(request)
        if request.community != self.community:
            return  # wrong community: drop the request like a real agent
        self.transport.sendto(self._reply(request), addr)

    def _reply(self, request: SnmpRequest) -> bytes:
        varbinds = b""
        for oid in request.oids:
            tag, value = self.values.get(oid, (NO_SUCH_OBJECT, b""))
            varbinds += _tlv(SEQUENCE, _object_identifier(oid) + _value(tag, value))
        pdu = _tlv(
            GET_RESPONSE,
            _integer(request.request_id)
            + _integer(self.error_status)
            + _integer(self.error_index)
            + _tlv(SEQUENCE, varbinds),
        )
        return _tlv(SEQUENCE, _integer(SNMP_V2C) + _tlv(OCTET_STRING, request.community) + pdu)


@pytest.fixture
async def snmp_agent() -> AsyncIterator[Callable[..., Awaitable[tuple[int, FakeSnmpAgent]]]]:
    """Start SNMPv2c agents on 127.0.0.1; yields a factory returning (port, agent)."""
    transports: list[asyncio.DatagramTransport] = []

    async def start(**kwargs: Any) -> tuple[int, FakeSnmpAgent]:
        loop = asyncio.get_running_loop()
        transport, protocol = await loop.create_datagram_endpoint(
            lambda: FakeSnmpAgent(**kwargs), local_addr=("127.0.0.1", 0)
        )
        assert isinstance(transport, asyncio.DatagramTransport)
        assert isinstance(protocol, FakeSnmpAgent)
        transports.append(transport)
        return int(transport.get_extra_info("sockname")[1]), protocol

    yield start
    for transport in transports:
        transport.close()


# --- Queries over the wire, through pysnmp -----------------------------------


async def test_snmp_system_gets_the_system_mib_from_a_v2c_agent(snmp_agent):
    port, agent = await snmp_agent()

    result = await probes.snmp_system("127.0.0.1", port, SnmpCredentials(community="public"), 2.0)

    assert result == EXPECTED_SYSTEM
    [request] = agent.requests
    assert (request.version, request.community, request.pdu_type) == (
        SNMP_V2C,
        b"public",
        GET_REQUEST,
    )
    assert request.oids == list(probes.SYSTEM_OIDS.values())


async def test_snmp_probe_reads_the_system_mib_from_a_v2c_only_agent(snmp_agent):
    port, agent = await snmp_agent()  # ignores the v3 discovery that opens every SNMP probe
    creds = SnmpCredentials(community="public")

    result = await probes.snmp_probe("127.0.0.1", port, ProbeContext(1.0, snmp=creds))

    assert result.state == "open"
    assert result.version == EXPECTED_SYSTEM["sys_descr"]
    assert result.details == {**EXPECTED_SYSTEM, "snmp_version": "2c"}
    assert agent.datagrams == [probes.SNMPV3_DISCOVERY, agent.datagrams[1]]
    assert len(agent.requests) == 1


@pytest.mark.parametrize(
    ("error_status", "name"),
    [(2, "noSuchName"), (5, "genErr"), (16, "authorizationError")],
)
async def test_snmp_system_raises_the_error_status_an_agent_returns(snmp_agent, error_status, name):
    port, _ = await snmp_agent(error_status=error_status, error_index=1)
    creds = SnmpCredentials(community="public")

    with pytest.raises(RuntimeError, match=f"^{name}$"):
        await probes.snmp_system("127.0.0.1", port, creds, 2.0)


async def test_snmp_probe_reports_an_agent_error_status_without_inventing_values(snmp_agent):
    port, _ = await snmp_agent(error_status=16, error_index=1)
    creds = SnmpCredentials(community="public")

    result = await probes.snmp_probe("127.0.0.1", port, ProbeContext(1.0, snmp=creds))

    assert result.state == "filtered"  # discovery was ignored and the GET failed
    assert result.version == ""
    assert result.details == {"snmp_error": "authorizationError"}


async def test_snmp_probe_reports_a_rejected_community_without_leaking_it(snmp_agent):
    port, agent = await snmp_agent(community=b"public")
    creds = SnmpCredentials(community="s3cret-community")

    result = await probes.snmp_probe("127.0.0.1", port, ProbeContext(0.3, snmp=creds))

    assert result.state == "filtered"
    assert result.version == ""
    assert result.details["snmp_error"].startswith("No SNMP response")
    assert "s3cret-community" not in str(result.details)
    assert [request.community for request in agent.requests] == [b"s3cret-community"]


# --- SNMPv3 credentials handed to pysnmp -------------------------------------


@pytest.fixture
def fake_hlapi(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Replace pysnmp's client with a recorder, keeping the real protocol constants."""
    state: dict[str, Any] = {
        "usm": [],
        "community": [],
        "closed": 0,
        "get_calls": 0,
        "error": None,
        "status": None,
        "binds": [
            (probes.SYSTEM_OIDS["sys_descr"], "Linux router"),
            (probes.SYSTEM_OIDS["sys_object_id"], "1.3.6.1.4.1.9.1.1"),
            (probes.SYSTEM_OIDS["sys_name"], "edge-1"),
        ],
    }

    class FakeEngine:
        def close_dispatcher(self) -> None:
            state["closed"] += 1

    class FakeTransportTarget:
        @classmethod
        async def create(cls, address: tuple[str, int], **kwargs: Any) -> FakeTransportTarget:
            state["target"] = (address, kwargs)
            return cls()

    def fake_usm_user(user: str, **kwargs: Any) -> tuple[str, str]:
        state["usm"].append((user, kwargs))
        return ("usm", user)

    def fake_community_data(community: str, **kwargs: Any) -> tuple[str, str]:
        state["community"].append((community, kwargs))
        return ("community", community)

    async def fake_get_cmd(
        engine: Any, auth: Any, target: Any, context: Any, *var_objects: Any
    ) -> tuple[Any, Any, int, list[tuple[str, str]]]:
        state["get_calls"] += 1
        state["auth"] = auth
        state["var_objects"] = var_objects
        return state["error"], state["status"], 0, state["binds"]

    monkeypatch.setattr(hlapi, "SnmpEngine", FakeEngine)
    monkeypatch.setattr(hlapi, "UdpTransportTarget", FakeTransportTarget)
    monkeypatch.setattr(hlapi, "Udp6TransportTarget", FakeTransportTarget)
    monkeypatch.setattr(hlapi, "UsmUserData", fake_usm_user)
    monkeypatch.setattr(hlapi, "CommunityData", fake_community_data)
    monkeypatch.setattr(hlapi, "get_cmd", fake_get_cmd)
    return state


async def test_snmp_system_sends_one_get_for_the_system_oids_with_v2c(fake_hlapi):
    result = await probes.snmp_system("127.0.0.1", 1161, SnmpCredentials(community="public"), 3.0)

    assert result == {
        "sys_descr": "Linux router",
        "sys_object_id": "1.3.6.1.4.1.9.1.1",
        "sys_name": "edge-1",
    }
    assert fake_hlapi["community"] == [("public", {"mpModel": 1})]
    assert fake_hlapi["usm"] == []
    assert fake_hlapi["get_calls"] == 1
    assert len(fake_hlapi["var_objects"]) == len(probes.SYSTEM_OIDS)
    assert fake_hlapi["target"] == (("127.0.0.1", 1161), {"timeout": 3.0, "retries": 0})
    assert fake_hlapi["closed"] == 1


async def test_snmp_system_fills_varbinds_the_agent_omitted_with_empty_strings(fake_hlapi):
    fake_hlapi["binds"] = [(probes.SYSTEM_OIDS["sys_name"], "edge-1")]

    result = await probes.snmp_system("127.0.0.1", 1161, SnmpCredentials(community="public"), 3.0)

    assert result == {"sys_descr": "", "sys_object_id": "", "sys_name": "edge-1"}


async def test_snmp_system_redacts_secrets_from_error_indications(fake_hlapi):
    fake_hlapi["error"] = "bad community s3cret-community"
    creds = SnmpCredentials(community="s3cret-community")

    with pytest.raises(RuntimeError, match=r"^bad community \*\*\*$"):
        await probes.snmp_system("127.0.0.1", 1161, creds, 3.0)

    assert fake_hlapi["closed"] == 1  # the dispatcher is closed even when the GET fails


@pytest.mark.parametrize(
    ("protocol", "constant"),
    [
        ("MD5", "USM_AUTH_HMAC96_MD5"),
        ("SHA", "USM_AUTH_HMAC96_SHA"),
        ("SHA224", "USM_AUTH_HMAC128_SHA224"),
        ("SHA256", "USM_AUTH_HMAC192_SHA256"),
        ("SHA384", "USM_AUTH_HMAC256_SHA384"),
        ("SHA512", "USM_AUTH_HMAC384_SHA512"),
    ],
)
async def test_snmpv3_authentication_protocols_map_to_usm_algorithms(
    fake_hlapi, protocol, constant
):
    creds = SnmpCredentials(user="monitor", auth_key="authpass1", auth_protocol=protocol)

    await probes.snmp_system("127.0.0.1", 1161, creds, 3.0)

    [(user, kwargs)] = fake_hlapi["usm"]
    assert user == "monitor"
    assert kwargs["authKey"] == "authpass1"
    assert kwargs["privKey"] is None
    assert kwargs["authProtocol"] == getattr(hlapi, constant)
    assert kwargs["privProtocol"] == hlapi.USM_PRIV_NONE


@pytest.mark.parametrize(
    ("protocol", "constant"),
    [
        ("DES", "USM_PRIV_CBC56_DES"),
        ("AES", "USM_PRIV_CFB128_AES"),
        ("AES128", "USM_PRIV_CFB128_AES"),
        ("AES192", "USM_PRIV_CFB192_AES_BLUMENTHAL"),
        ("AES256", "USM_PRIV_CFB256_AES_BLUMENTHAL"),
        ("AES192C", "USM_PRIV_CFB192_AES"),
        ("AES256C", "USM_PRIV_CFB256_AES"),
    ],
)
async def test_snmpv3_privacy_protocols_map_to_usm_algorithms(fake_hlapi, protocol, constant):
    creds = SnmpCredentials(
        user="monitor", auth_key="authpass1", priv_key="privpass1", priv_protocol=protocol
    )

    await probes.snmp_system("127.0.0.1", 1161, creds, 3.0)

    [(_, kwargs)] = fake_hlapi["usm"]
    assert kwargs["privKey"] == "privpass1"
    assert kwargs["authProtocol"] == hlapi.USM_AUTH_HMAC96_SHA
    assert kwargs["privProtocol"] == getattr(hlapi, constant)


async def test_snmpv3_user_without_keys_uses_no_auth_and_no_priv(fake_hlapi):
    creds = SnmpCredentials(user="monitor")

    await probes.snmp_system("127.0.0.1", 1161, creds, 3.0)

    [(user, kwargs)] = fake_hlapi["usm"]
    assert user == "monitor"
    assert kwargs["authKey"] is None
    assert kwargs["privKey"] is None
    assert kwargs["authProtocol"] == hlapi.USM_AUTH_NONE
    assert kwargs["privProtocol"] == hlapi.USM_PRIV_NONE
    assert fake_hlapi["community"] == []


@pytest.mark.parametrize(
    ("kwargs", "level"),
    [
        ({"user": "monitor"}, "noAuthNoPriv"),
        ({"user": "monitor", "auth_key": "authpass1"}, "authNoPriv"),
        (
            {"user": "monitor", "auth_key": "authpass1", "priv_key": "privpass1"},
            "authPriv",
        ),
    ],
)
async def test_snmp_probe_reports_the_v3_security_level_it_used(
    udp_server, fake_hlapi, kwargs, level
):
    port, _ = await udp_server(fixture_bytes("snmpv3-report.bin"))

    result = await probes.snmp_probe(
        "127.0.0.1", port, ProbeContext(1.0, snmp=SnmpCredentials(**kwargs))
    )

    assert result.state == "open"
    assert result.version == "Linux router"
    assert result.details["engine_id"] == "80001f88808aa1f93d7edcc66a00000000"
    assert result.details["snmp_version"] == "3"
    assert result.details["snmp_security_level"] == level
    assert result.details["sys_descr"] == "Linux router"
    assert result.details["sys_object_id"] == "1.3.6.1.4.1.9.1.1"
    assert result.details["sys_name"] == "edge-1"
    assert "snmp_error" not in result.details
