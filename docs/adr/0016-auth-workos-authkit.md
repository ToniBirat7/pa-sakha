# 0016. Authentication with WorkOS AuthKit; native clients via system browser and PKCE

- Status: Accepted
- Date: 2026-09-25
- Deciders: founder

## Context

Web, Android (Expo) and Windows (Tauri) share one backend and one identity.
The founder already runs WorkOS AuthKit in IdeaBin (IdeaBin ADR 0003): hosted, social and passwordless login, MFA, enterprise SSO later.
RFC 8252 requires native apps to use the system browser with PKCE, never an embedded webview ([RFC 8252](https://www.rfc-editor.org/rfc/rfc8252)).
Signup must record 18+ confirmation (ADR 0011).

## Options considered

1. WorkOS AuthKit - known from IdeaBin, hosted, free tier large.
2. Clerk - strong React and Expo SDKs, smaller free tier.
3. Self-hosted (Better Auth, Keycloak) - full control, more ops, TypeScript or Java service beside the Python API.

## Decision

WorkOS AuthKit.
- Web: AuthKit hosted login, session handled by the API.
- Android: system browser (Custom Tabs via `expo-web-browser`), PKCE, redirect through a verified Android App Link on our domain; a reverse-domain private-use scheme is the fallback (RFC 8252 section 7).
- Windows and macOS: system browser, PKCE, loopback redirect on `127.0.0.1` with a random port (RFC 8252 section 7.3).
- No device-code flow as the primary login.
- The Python API verifies AuthKit tokens; our `users` table mirrors identity by WorkOS user id and stores the 18+ confirmation with a timestamp.
- Auth stays behind one backend module so the provider can be replaced.

## Consequences

- Identity lives with a vendor; mitigated by mirroring users locally.
- Account deletion must also delete the WorkOS user and destroy the user's data key (ADR 0009).
