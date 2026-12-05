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
- The browser mobile portal now accepts the six-digit short-lived pairing code shown by the desktop pairing flow, sends `PAIR_REQUEST`, stores the returned device credential in `sessionStorage`, and authenticates with `AUTHENTICATE` on reconnect within that tab session.
- Browser remote actions and chat submission are gated in the UI until the WebSocket receives `DEVICE_ONLINE` after authentication. Closing the tab clears the browser's session-scoped credential; the browser must be paired again in a new tab session.
- Pairing offers are now consumed on first successful pairing, preventing reuse of the same code/token. Pairing still relies on possession of a short-lived code. Failed pairing attempts are limited to five per source IP per rolling 60-second window; explicit desktop-side approval is not yet implemented.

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


### Browser pairing notes

- Open the mobile portal from the same gateway and enter the current six-digit pairing code displayed by the trusted desktop pairing UI.
- Do not share pairing codes. They are short-lived and single-use, but gateway-side failed attempts are limited to five per source IP per rolling 60-second window.
- Browser credentials are held in tab-scoped `sessionStorage`; they are not persisted across new tab sessions. This reduces long-term exposure but does not protect against malicious same-origin scripts while the tab is open.
- The gateway still does not validate WebSocket Origin headers or enforce TLS/WSS itself. Use only on trusted local networks until those protections are implemented.


## WebSocket transport hardening — Phase 6

The gateway now applies baseline WebSocket transport limits:

- Browser connections with an Origin header are accepted only when the origin matches the request's same origin or is listed in `BRAHMA_GATEWAY_ALLOWED_WS_ORIGINS` (comma-separated exact origins, such as `https://companion.example`).
- Native clients that omit the browser Origin header remain supported. This is not client authentication; device-secret authentication or pairing is still required before device messages.
- Incoming text messages are limited to 64 KiB by default. Configure `BRAHMA_GATEWAY_MAX_WS_MESSAGE_BYTES` to a value from 1 KiB through 1 MiB.
- Concurrent WebSocket connections are limited to 32 by default. Configure `BRAHMA_GATEWAY_MAX_WS_CONNECTIONS` from 1 through 256.
- Invalid origins are closed with policy code 1008, oversized messages with 1009, and connections over capacity with 1013.

These are per-process limits, not distributed controls. Reverse proxies should also enforce request/header/body limits and connection throttling. Origin validation is a browser CSWSH mitigation, not a substitute for authentication, TLS/WSS, or network access controls. Do not expose the gateway publicly until TLS/WSS, token lifecycle controls, OS-enforced skill isolation, and a full security review are complete.
