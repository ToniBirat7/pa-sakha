# 0019. Native sign-in brokered by our API; mobile redirect uses a private-use scheme first

- Status: Accepted
- Date: 2026-09-26
- Deciders: founder
- Refines: [0016](0016-auth-workos-authkit.md)

## Context

ADR 0016 chose WorkOS AuthKit with system-browser PKCE on every native client and verified Android App Links as the mobile redirect.
Research ([09-auth-native-clients.md](../research/09-auth-native-clients.md)) found three things that change the details.
AuthKit accepts PKCE with a client id and no secret, so native clients can sign in without a secret on the device.
Expo has open bugs where App Links through `openAuthSessionAsync` return no result or leave the browser open ([expo#19708](https://github.com/expo/expo/issues/19708), checked 2026-09-26).
WorkOS allows `http://127.0.0.1` with any port for native clients, per RFC 8252 ([WorkOS redirect URIs](https://workos.com/docs/sso/redirect-uris), checked 2026-09-26).

## Options considered

1. Devices talk to WorkOS directly (WorkOS examples): WorkOS code in every client, a crypto polyfill on Expo.
2. Our API brokers authorize, code exchange, refresh and logout, returns WorkOS tokens to the device, and stores no tokens.
3. Our API mints its own session tokens: rebuilds rotation and revocation that WorkOS already provides.

## Decision

- Option 2.
- Endpoints: `POST /v1/auth/native/authorize`, `/native/token`, `/native/refresh`, `/logout`; `GET/DELETE /v1/me`, `POST /v1/me/adult-confirmation`.
- Every request verifies the access token (RS256 only, exact issuer, `exp`, `iat`, `sub`, `sid`) and then looks the identity up in Postgres, so a deleted account is refused at once even with an unexpired token.
- Mobile redirect: one registered reverse-domain private-use scheme URI (RFC 8252 section 7.1) first; verified App Links become an upgrade once the Expo bugs are fixed.
- Desktop redirect: `http://127.0.0.1:<port>/callback` only, checked against look-alike hosts, userinfo, ports below 1024, queries and fragments.
- The 18+ confirmation is our own screen after first sign-in; every product route returns 403 until it is set (ADR 0011).
- Local development uses a `dev` auth mode (`dev:<subject>` tokens) that the settings refuse outside local and test.

## Consequences

- Clients know only our endpoints and a browser URL; replacing WorkOS touches one Python module.
- Two database lookups per request (identity, user); cache later if latency needs it.
- Before launch, three checks run once against the WorkOS production environment: custom scheme accepted, loopback with any port accepted, device refresh with client id only.
- Web sign-in (sealed cookie, the IdeaBin pattern) lands with the web app in M2.
