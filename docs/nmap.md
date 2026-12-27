<!--
SPDX-FileCopyrightText: 2016-2026 Thomas Vincent <thomasvincent@gmail.com>
SPDX-License-Identifier: MIT
-->

# hostcensus and nmap

nmap is the better network scanner. hostcensus is an inventory tool: it checks a known set
of services the same way each time and keeps a record you can compare. It can use nmap to
find hosts.

| | hostcensus | nmap |
| --- | --- | --- |
| Finding hosts | TCP connects, or nmap with `--backend nmap` | ICMP, ARP, TCP, UDP and more |
| TCP ports | Any, with full connects | Any, with full connects or raw packets |
| UDP ports | SNMP only | Any |
| Identifying services | SSH, SMTP, MySQL, HTTP, HTTPS, SNMP, and greetings from FTP, POP3 and IMAP | Thousands of signatures |
| Operating system detection | No | Yes |
| Scripts | No | Nmap Scripting Engine |
| Root or administrator rights | Never needed | Needed for raw-packet features |
| Largest target | An IPv4 `/8` per run | No fixed limit |
| Adjusting speed to the network | Fixed limits you set | Automatic |
| Saved format | JSON with a published schema, CSV | XML, text |
| Comparing scans | Built in, keeps failed checks separate | `ndiff` |
| History, certificate expiry | Built in | Through scripts and other tools |

Use nmap to investigate a host, to scan UDP, or to audit exposure. Use hostcensus to answer
"what is running here, and what changed since last week?" on a schedule.

hostcensus will not add raw-packet scans, operating system detection or a scripting
engine. The [roadmap](https://github.com/somethingwithproof/python-network-discovery-tool/blob/main/ROADMAP.md)
lists what is planned.
