# Security Policy

## Supported Versions

| Version | Supported |
| --- | --- |
| 0.1.x | Yes |

## Reporting a Vulnerability

Please do not open a public GitHub issue for security vulnerabilities.

Use GitHub's **Private Vulnerability Reporting** feature on this repository (Security -> Advisories -> Report a vulnerability) so the issue can be assessed and fixed before disclosure.

Please include:
- A clear description of the issue and its impact
- Reproduction steps, a malformed input or HTTP request, or a proof of concept
- Affected version or commit hash

I aim to acknowledge reports within 48 hours and provide a fix or mitigation plan as quickly as possible.

## Security Model

- **Network surface:** `tachyon serve` binds to `127.0.0.1` by default and is intended to sit behind a reverse proxy or API gateway for TLS, authentication, and per-client rate limiting.
- **HTTP hardening:** Request lines, header sizes, and methods are strictly bounded (`414`, `431`, `501`), and admission control sheds stale queued requests under overload.
- **Shard files:** Shard files (`*.idx`) are read-only and memory-mapped. Only serve shards built from trusted data sources; untrusted shard files are outside the threat model for production servers, though parser bugs and panics are still treated as security bugs.
- **Privacy:** Tachyon logs no search text, coordinates, or client IP addresses.
