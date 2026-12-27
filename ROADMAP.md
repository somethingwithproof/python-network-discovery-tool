<!--
SPDX-FileCopyrightText: 2026 Thomas Vincent <thomasvincent@gmail.com>
SPDX-License-Identifier: MIT
-->

# Roadmap

What hostcensus is working toward through 2027. Items are in order of priority
and have no fixed dates. Progress is tracked in the
[issues](https://github.com/somethingwithproof/python-network-discovery-tool/issues).

## Next

- Publish to PyPI, so `pipx install hostcensus` works.
- Scan larger networks: streamed results, a rate limit, and host discovery.
- Check port ranges and identify more services from their greetings.
- Report certificates that expire soon from a saved scan.
- Publish a documentation site.

## Later

- Send plain UDP probes for more services than SNMP.
- Remove the deprecated `netprobe` command in the next major release.
- Drop Python 3.12 when it reaches end of life in October 2028.

## Out of scope

- Logging in to devices. SNMP reads with credentials you supply are the exception.
- Vulnerability scanning, exploitation, or evading detection.
- Raw-packet scans and operating system fingerprinting. Use
  [nmap](https://nmap.org/) for those; hostcensus needs no special privileges.
- A web interface or a background service. Run hostcensus from cron or a systemd
  timer, and read its JSON.
