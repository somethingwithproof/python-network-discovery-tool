<!--
SPDX-FileCopyrightText: 2016-2026 Thomas Vincent <thomasvincent@gmail.com>
SPDX-License-Identifier: MIT
-->

# Large networks

Most formats hold every result until the scan ends, so they stop at 65,536 addresses.
`--format jsonl` writes each host as it finishes and keeps none of them, so it accepts
networks up to an IPv4 `/8`:

```bash
hostcensus scan 10.0.0.0/12 --max-hosts 1048576 --concurrency 2048 \
  --max-rate 5000 --no-dns --deadline 14400 --format jsonl -o scan.jsonl
```

The first line describes the scan, each host has a line of its own, and the last line
is a summary. Hosts that never answered are counted in the summary and have no line.
`diff` and `export` read the file directly. A file without a complete summary comes
from a scan that stopped early, and they refuse it unless you pass `--allow-partial`.

- `--max-rate` limits how many probes start each second. Use it to stay within what
  firewalls and connection-tracking tables on the path can handle. It does not limit
  the sweep that nmap runs with `--backend nmap`.
- `--discover` skips the full set of probes for hosts that stay silent on five common
  ports, which saves the most time when many ports are checked. Reports record that it
  was used, and comparisons warn when only one side used it.
- `--no-dns` skips reverse lookups. At most 16 run at once and each can wait 2 seconds,
  so on a large network they can take longer than the probes.
- `--deadline` defaults to one hour. Raise it for a scan that needs longer. It ends the
  probing; when another program reads the output, hostcensus still waits for that program
  to take the hosts that finished.
- `jsonl` cannot be combined with `--history` or `--save-snapshot`.

## Measured time and memory

These runs checked one port on loopback addresses, which refuse at once, with
`--concurrency 1000`. Real networks are slower, because silent addresses cost a full
timeout.

| Network | Hosts | Time | Peak memory |
| --- | --- | --- | --- |
| `/16`, JSON | 65,534 | 3.6 s | 184 MB |
| `/16`, JSON Lines | 65,534 | 3.2 s | 56 MB |
| `/14`, JSON Lines | 262,142 | 13.2 s | 56 MB |
| `/12`, JSON Lines | 1,048,574 | 52.8 s | 56 MB |

To estimate a scan of mostly silent addresses, multiply addresses by ports by the timeout
(0.3 seconds for most checks) and divide by `--concurrency`. With `--retries N`, multiply by
N + 1.
