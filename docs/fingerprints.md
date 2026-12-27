<!--
SPDX-FileCopyrightText: 2016-2026 Thomas Vincent <thomasvincent@gmail.com>
SPDX-License-Identifier: MIT
-->

# Fingerprints

Each open service is fingerprinted from what it sends before any login. Nothing authenticates except the SNMP query, and only when you supply credentials.

| Probe | Reads | `version` | `details` keys |
| --- | --- | --- | --- |
| `ssh` | RFC 4253 identification line | software, e.g. `OpenSSH_10.0` | `protocol`, `software`, `comments` |
| `smtp` | `220` greeting; no `EHLO`, `STARTTLS` or mail command is sent | text after the host name, e.g. `ESMTP Postfix` | `host`, `software`, `banner`, or `error` |
| `banner` | First line the server sends unprompted | software text when the protocol is recognized | `banner`, and `protocol`, `software`, `host` when recognized |
| `mysql` | MySQL/MariaDB initial handshake | server version | `server_version`, `flavor`, `auth_plugin`, or `error_code`/`error` |
| `http` | `HEAD /` response | `Server` header | `status`, `server` |
| `https` | TLS handshake, certificate, `HEAD /` | `Server` header | `tls_version`, `cert_verified`, `cert_verify_error`, `cert_subject`, `cert_issuer`, `cert_sans`, `cert_not_before`, `cert_not_after` (UTC ISO 8601), `cert_self_signed`, `status`, `server` |
| `snmp` | SNMPv3 discovery; with credentials, GET of sysDescr, sysObjectID, sysName | sysDescr | `engine_id`; with credentials `snmp_version`, `sys_descr`, `sys_object_id`, `sys_name`, or `snmp_error` |

A hostname target is resolved once per host and every probe connects to that address, recorded as `address` in the results; the name is used only for TLS SNI, certificate verification and the HTTP `Host` header. A name that does not resolve gives `unknown` states and a `Cannot resolve` error. Reverse DNS names are kept only when they contain hostname characters, and at most 16 lookups run at once. HTTPS uses certificate and hostname verification against the system store or `--tls-ca-file`. The trust store is loaded once for the scan and reused for every HTTPS probe. The TCP connect and the TLS handshake are timed separately, so a port that accepts connections but stalls the handshake is `open` with `tls_error`, not `filtered`. If verification fails, the result records `cert_verified: false` and `cert_verify_error`; it does not retry with weaker settings or send an HTTP request. Certificate details and HTTP headers are collected only after verification succeeds. Supply the correct CA bundle for private-CA services. Older reports may contain `cert_read_unverified`, which current probes no longer produce.

The `version` of a mail or FTP greeting leaves out times and session IDs, which would look like a change in every comparison; `banner` keeps the whole line.

Banner text is reduced to printable characters and capped at 256 characters before it is stored or shown. Reads are bounded too: 4 KiB per line, 4 KiB for a MySQL greeting, 16 KiB of HTTP headers. An SNMP engine ID longer than 32 octets is truncated before it is stored. HTTP and HTTPS send a Host header with an IPv6 address in brackets and with the port when it is not 80 or 443. CSV cells that start with a spreadsheet formula trigger are prefixed so the cell stays text.
