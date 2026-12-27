<!--
SPDX-FileCopyrightText: 2016-2026 Thomas Vincent <thomasvincent@gmail.com>
SPDX-License-Identifier: MIT
-->

# Troubleshooting

## A host is reported as down but it is running

hostcensus counts a host as up when any check gets an answer, including a refusal. A host
whose firewall drops every packet looks down. Check a port that you know is open with
`--ports`, leave out `--discover`, or use `--backend nmap` as root, which also tries ICMP and
ARP.

## An SNMP device shows as closed or filtered

Without credentials only SNMPv3 agents answer. For a device that speaks v1 or v2c, supply its
community in `HOSTCENSUS_SNMP_COMMUNITY` or with `--snmp-community-file`. See
[SNMP credentials](configuration.md#snmp-credentials).

## Open ports are missed on a slow link

Most checks wait 0.3 seconds. `--timeout` does not change that for built-in connect checks; set
`timeout` for the service in the [configuration file](configuration.md#services). If packets
are lost, add `--retries 1`.

## A state is "unknown"

The check failed on your side or ran out of time, so hostcensus cannot tell. The report's
`errors` field gives the reason. An `unknown` port is never reported as closed.

## "open files" fails in preflight

Each check needs a socket. Raise the limit with `ulimit -n 8192`, or lower `--concurrency`.

## A certificate says it failed verification

hostcensus checks certificates against the system store. For a private authority, pass its
bundle with `--tls-ca-file`. hostcensus does not collect details from a certificate it
cannot verify.

## The scan stopped with exit code 4

It reached `--deadline`, one hour by default. The report holds the hosts that finished. Raise
the deadline, or see [large networks](large-networks.md).

## diff refuses a file as incomplete

The file comes from a scan that stopped early. Scan again, or pass `--allow-partial` to compare
only what it reached.

## compare says the scans have different targets

`compare` needs two scans of the same target and ports. Use `diff` for files with different
ones; it warns and compares what both cover.

## Can it log in to devices?

No. It reads what a service offers before login. The one exception is an SNMP query with
credentials that you supply.

## Is it safe to run on production systems?

Checks are ordinary connections, and HTTP checks send one `HEAD /` request. Intrusion detection
may still report them, and old or embedded devices can react badly to any scan. Agree the time
with whoever runs the network, start small, and set `--max-rate`.
