# SPDX-FileCopyrightText: 2026 Thomas Vincent <thomasvincent@gmail.com>
# SPDX-License-Identifier: MIT

"""Scan targets as address ranges, so their size never decides how much memory they use."""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from itertools import batched, chain, groupby
from pathlib import Path

from hostcensus.probes import clean

# Largest network accepted by the formats that hold every result in memory.
MAX_HOSTS = 65536
# Largest network accepted when results are streamed: an IPv4 /8.
MAX_STREAM_HOSTS = 2**24
MAX_TARGETS_FILE = 2**20
SCOPE_ERROR = "IPv6 scope identifiers are not supported"

# Applied with fullmatch: "$" with match() also accepts a trailing newline.
_HOSTNAME_LABEL = re.compile(r"(?!-)[A-Za-z0-9-]{1,63}(?<!-)")

type Address = ipaddress.IPv4Address | ipaddress.IPv6Address
type Network = ipaddress.IPv4Network | ipaddress.IPv6Network

_MAPPED = ipaddress.IPv6Network("::ffff:0:0/96")
# RFC 6052 well-known prefix: a NAT64 gateway forwards these to the embedded IPv4.
_NAT64 = ipaddress.IPv6Network("64:ff9b::/96")
_6TO4 = ipaddress.IPv6Network("2002::/16")


def validate_target(target: str) -> str:
    """Return target if it is an IP address or a DNS name, else raise ValueError.

    The nmap backend passes the value to the nmap command line, so anything
    that could be read as an option (leading "-") or contains whitespace is
    rejected for every backend.
    """
    if "%" in target:
        raise ValueError(SCOPE_ERROR)
    try:
        return str(ipaddress.ip_address(target))
    except ValueError:
        pass

    labels = target.split(".")
    # A purely numeric last label means a malformed IPv4 address, not a hostname.
    if (
        len(target) > 253
        or not all(_HOSTNAME_LABEL.fullmatch(label) for label in labels)
        or labels[-1].isdigit()
    ):
        raise ValueError(f"Invalid target: {target!r}")
    return target


def stored_target(value: object) -> str:
    """A target read back from a snapshot, report or history database.

    It must already be in validate_target's canonical form, so a file cannot
    carry control characters, markup or option-like text into output.
    """
    if not isinstance(value, str) or validate_target(value) != value:
        raise ValueError(f"invalid stored address {clean(str(value), 64)!r}")
    return value


def canonical_network(value: str) -> Network:
    """Parse a prefix, rewriting IPv4-mapped IPv6 as the IPv4 range it denotes.

    The socket layer sends ::ffff:a.b.c.d to a.b.c.d over IPv4, so both
    spellings must expand, exclude and compare as one host.
    """
    network = ipaddress.ip_network(value, strict=False)
    if isinstance(network, ipaddress.IPv6Network) and network.subnet_of(_MAPPED):
        mapped = int(network.network_address) & 0xFFFFFFFF
        return ipaddress.IPv4Network((mapped, network.prefixlen - 96))
    return network


@dataclass(frozen=True, slots=True, order=True)
class AddressRange:
    """Consecutive addresses of one IP version, both ends included."""

    version: int
    first: int
    last: int

    @classmethod
    def of(cls, network: Network) -> AddressRange:
        return cls(network.version, int(network.network_address), int(network.broadcast_address))

    @classmethod
    def hosts(cls, network: Network) -> AddressRange:
        """The addresses network.hosts() yields, without enumerating them.

        IPv4 leaves out the network and broadcast addresses and IPv6 the
        subnet-router anycast address, except in prefixes of one or two hosts.
        """
        whole = cls.of(network)
        if network.num_addresses <= 2:
            return whole
        last = whole.last - 1 if network.version == 4 else whole.last
        return cls(network.version, whole.first + 1, last)

    def __len__(self) -> int:
        return self.last - self.first + 1

    def __iter__(self) -> Iterator[str]:
        make = ipaddress.IPv4Address if self.version == 4 else ipaddress.IPv6Address
        return (str(make(value)) for value in range(self.first, self.last + 1))

    def without(self, other: AddressRange) -> Iterator[AddressRange]:
        """What is left of this range once other is removed: zero, one or two ranges."""
        if self.version != other.version or other.last < self.first or self.last < other.first:
            yield self
            return
        if self.first < other.first:
            yield AddressRange(self.version, self.first, other.first - 1)
        if other.last < self.last:
            yield AddressRange(self.version, other.last + 1, self.last)


def merged(ranges: Iterable[AddressRange]) -> list[AddressRange]:
    """Sorted ranges with overlaps and neighbours joined, so no host is scanned twice."""
    result: list[AddressRange] = []
    for held in sorted(ranges):
        if result and result[-1].version == held.version and held.first <= result[-1].last + 1:
            last = max(result[-1].last, held.last)
            result[-1] = AddressRange(held.version, result[-1].first, last)
        else:
            result.append(held)
    return result


def split_targets(network: str) -> list[str]:
    """The targets in a comma-separated list."""
    parts = [part.strip() for part in network.split(",")]
    if not all(parts):
        raise ValueError("empty target")
    return parts


def read_targets(path: Path) -> list[str]:
    """Targets from a file: one per line, with blank lines and # comments ignored."""
    with path.open("rb") as handle:
        data = handle.read(MAX_TARGETS_FILE + 1)
    if len(data) > MAX_TARGETS_FILE:
        raise ValueError(f"{path} is larger than {MAX_TARGETS_FILE} bytes")
    lines = (line.partition("#")[0].strip() for line in data.decode("utf-8").splitlines())
    targets = [line for line in lines if line]
    if not targets:
        raise ValueError(f"{path} lists no targets")
    return targets


def _blocked_ranges(network: Network) -> Iterator[AddressRange]:
    """Every address an exclusion covers, including the other spellings of its hosts.

    An IPv4 host is also reachable through its NAT64 and 6to4 addresses.
    Its IPv4-mapped form is already IPv4 here (see canonical_network), except
    for an IPv6 exclusion wide enough to contain the whole mapped prefix.
    """
    blocked = AddressRange.of(network)
    yield blocked
    if network.version == 4:
        nat64, sixtofour = int(_NAT64.network_address), int(_6TO4.network_address)
        yield AddressRange(6, nat64 | blocked.first, nat64 | blocked.last)
        yield AddressRange(
            6, sixtofour | blocked.first << 80, sixtofour | blocked.last << 80 | (1 << 80) - 1
        )
    elif isinstance(network, ipaddress.IPv6Network) and network.supernet_of(_MAPPED):
        yield AddressRange(4, 0, 0xFFFFFFFF)


@dataclass(frozen=True, slots=True)
class TargetSet:
    """The hosts of one scan, in address order: ranges, or a single DNS name."""

    ranges: tuple[AddressRange, ...] = ()
    name: str | None = None
    # Set when the ranges are exactly one prefix, which nmap can sweep whole.
    prefix: Network | None = None

    @classmethod
    def parse(
        cls, network: str, max_hosts: int = MAX_HOSTS, exclusions: Iterable[str] = ()
    ) -> TargetSet:
        """Bound the size before filtering; exclusions never justify a huge range."""
        try:
            return cls._parse(network, max_hosts, exclusions)
        except ValueError as e:
            raise ValueError(f"Invalid network format: {e}") from e

    @classmethod
    def _parse(cls, network: str, max_hosts: int, exclusions: Iterable[str]) -> TargetSet:
        if type(max_hosts) is not int or not 1 <= max_hosts <= MAX_STREAM_HOSTS:
            raise ValueError(f"host limit must be from 1 to {MAX_STREAM_HOSTS}")
        blocked = [cls._exclusion(value) for value in exclusions]
        if "%" in network:
            raise ValueError(SCOPE_ERROR)
        parts = split_targets(network)
        nets: list[Network] = []
        for part in parts:
            try:
                nets.append(canonical_network(part))
            except ValueError:
                if "/" in part:
                    raise
                name = validate_target(part)
                if len(parts) > 1:
                    raise ValueError(f"{name} is a hostname; scan it on its own") from None
                if blocked:
                    raise ValueError("IP exclusions require an IP or CIDR target") from None
                return cls(name=name)
        whole_nets = merged(AddressRange.of(net) for net in nets)
        size = sum(held.last - held.first + 1 for held in whole_nets)
        if size > max_hosts:
            raise ValueError(f"Network too large: {size} addresses (max {max_hosts})")
        ranges = merged(AddressRange.hosts(net) for net in nets)
        for exclusion in blocked:
            for hole in _blocked_ranges(exclusion):
                ranges = [left for held in ranges for left in held.without(hole)]
        if not ranges:
            raise ValueError("No targets remain after exclusions")
        whole = len(nets) == 1 and "/" in network and ranges == [AddressRange.hosts(nets[0])]
        return cls(tuple(ranges), prefix=nets[0] if whole else None)

    @staticmethod
    def _exclusion(value: str) -> Network:
        if "%" in value:
            raise ValueError(SCOPE_ERROR)
        return canonical_network(value)

    def __len__(self) -> int:
        return 1 if self.name is not None else sum(map(len, self.ranges))

    def __iter__(self) -> Iterator[str]:
        if self.name is not None:
            yield self.name
        for held in self.ranges:
            yield from held

    def blocks(self, size: int = MAX_HOSTS) -> Iterator[tuple[Network | None, tuple[str, ...]]]:
        """Consecutive groups of at most size hosts, each with its prefix when it is one.

        The nmap backend sweeps one block at a time, so its XML output and the
        set of answers stay bounded on networks of any size.
        """
        if self.prefix is None or self.prefix.num_addresses <= size:
            # nmap scans one IP version per run, so a block never mixes them.
            for _, held in groupby(self.ranges, key=lambda part: part.version):
                for hosts in batched(chain.from_iterable(held), size):
                    yield self.prefix, hosts
            return
        length = self.prefix.max_prefixlen - (size.bit_length() - 1)
        remaining = iter(self)
        [usable] = self.ranges
        for subnet in self.prefix.subnets(new_prefix=length):
            part = AddressRange.of(subnet)
            count = min(part.last, usable.last) - max(part.first, usable.first) + 1
            yield subnet, tuple(ip for _, ip in zip(range(count), remaining, strict=False))


def expand_targets(
    network: str, max_hosts: int = MAX_HOSTS, exclusions: Iterable[str] = ()
) -> list[str]:
    """Every host in network as a list; TargetSet does the same without holding them."""
    return list(TargetSet.parse(network, max_hosts, exclusions))
