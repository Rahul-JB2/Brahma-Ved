# Brahma-Ved Security Hardening

## Scope

This change applies a safe default to Brahma Connect. The gateway is disabled unless explicitly enabled in local configuration, binds to loopback by default, and does not advertise itself through mDNS by default.

## Why

The current gateway exposes management routes for device listing, pairing, revocation, logs, pending requests, and remote command execution without an API authentication dependency. Its previous default bind address (0.0.0.0) made those routes reachable on every network interface. Pairing credentials on the WebSocket do not protect the separate REST management routes.

## Enabling the gateway

Do not enable network-facing gateway access on an untrusted network. The gateway now has baseline bearer-token authentication for management routes, but it still lacks administrator roles, token rotation, rate limiting, and built-in TLS. Loopback binding reduces network exposure but is not a substitute for complete authorization or transport encryption.

The gateway may be explicitly enabled for local development by setting enabled to true and retaining host as 127.0.0.1. Do not change the host to 0.0.0.0 until TLS/WSS, WebSocket origin validation, rate limiting, token lifecycle controls, and authorization tests are implemented.

## Gateway authentication — Phase 3

- Every `/gateway/*` REST management endpoint now requires `Authorization: Bearer <token>`.
- Set `BRAHMA_GATEWAY_ADMIN_TOKEN` in the process environment to a long, random secret. The server fails closed (401) when it is unset. Keep it out of source control and logs.
- `/health` and the mobile portal remain public; they do not expose the management operations.
- Legacy WebSocket `HELLO` auto-pairing is disabled. Devices must use a stored device secret (`AUTHENTICATE`) or a short-lived pairing offer token (`PAIR_REQUEST`) before sending device messages.
- The Android client no longer sends legacy `HELLO` when it has no credential or pairing offer; it now asks the user to scan a fresh desktop pairing QR code.
- The local Python command fallback adds the bearer token from `BRAHMA_GATEWAY_ADMIN_TOKEN` when calling `/gateway/execute`. If the variable is unset, it skips that HTTP fallback and uses the in-process service route.
- The browser mobile portal still uses the legacy `HELLO` flow and is not yet compatible with secure device pairing. Do not rely on its live remote-control/WebSocket features until that client is updated.

This is a baseline authentication boundary, not a complete remote-access security solution. It does not yet provide per-admin roles, token rotation/revocation, CSRF protections for browser clients, request rate limits, WebSocket origin validation, or TLS.

## Remaining required work

- Add administrator roles, token rotation/revocation, and rate limiting.
- Validate WebSocket origins, message sizes, and connection limits.
- Use TLS/WSS for remote connections and secure certificate lifecycle management.
- Replace the skill subprocess check with OS-enforced isolation; AST checks and timeouts are not a security sandbox.
- Move API credentials to OS-backed secret storage.
- Replace dashboard AES-CBC with authenticated encryption (AES-GCM or ChaCha20-Poly1305) and proper key derivation.
- Add security tests and run the complete test suite on supported platforms.

## Important

This phase is a risk-reduction change, not a complete security certification or penetration test. Existing user configuration files can override these defaults; review config/brahma_connect.json on machines where the gateway was previously enabled.


## Project Ultron hardening — Phase 2

The following high-impact actions are now opt-in by default:

- Generated skill test code is not executed by the current subprocess runner unless
  `BRAHMA_ALLOW_UNSANDBOXED_SKILL_TESTS=1` is explicitly set for trusted local development.
  The runner is a child process with a timeout, **not** an OS-enforced sandbox.
- Missing Python packages are not installed automatically unless
  `BRAHMA_ALLOW_SKILL_DEPENDENCY_INSTALL=1` is explicitly set after reviewing dependencies.
- Auto-heal may synthesize and validate a proposed patch, but it will not write source files
  unless `BRAHMA_ALLOW_AUTOMATIC_PATCHES=1` is explicitly set.

These switches are compatibility/safety gates, not a substitute for a proper sandbox,
package allowlist, dependency pinning and hash verification, code review, or signed patch
workflow. Do not enable them for untrusted generated code.
