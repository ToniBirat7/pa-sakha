# 09 - Native client auth with WorkOS AuthKit (Android, Windows, macOS, web)

Research date: 2026-09-26; every source below was checked on that date.
Scope: how the Expo Android app and the Tauri desktop apps sign in with AuthKit per [ADR 0016](../adr/0016-auth-workos-authkit.md), how the Python API verifies them, and how logout, account deletion and the 18+ gate ([ADR 0011](../adr/0011-user-safety-and-compliance.md)) fit with crypto-shred ([ADR 0017](../adr/0017-envelope-encryption-and-crypto-shred-scope.md)).
Convention: a claim with a URL was read in that source; "(unverified)" means the sources are silent or conflict and it must be tested before launch.

## TL;DR

1. AuthKit supports public clients with PKCE and no client secret; `client_id` plus `code_verifier` is enough for the code exchange.
2. Loopback `http://127.0.0.1` with a wildcard port is allowed for native clients, including in production; custom schemes work in WorkOS's own examples but production acceptance is unverified.
3. Access tokens are RS256 JWTs (default 5 minutes) verified against `https://api.workos.com/sso/jwks/<client_id>`; refresh tokens rotate on every use with a 30-second replay grace.
4. Recommended: WorkOS tokens live on the device, and our API brokers the code exchange, refresh and logout (stateless, stores no tokens) so the WorkOS integration stays in one Python module.
5. The 18+ confirmation cannot be collected inside hosted AuthKit; it is our own screen after first sign-in, enforced server-side.
6. `workos` 10.5.0 (2026-09-24, MIT) has async clients and first-class PKCE helpers; pin `>=10.5,<11` because 2026 brought five major versions.
7. AuthKit is free to 1M MAU; WorkOS terms name no country restrictions.

## 1. Public native clients with PKCE, no client secret

- WorkOS: PKCE is for "public clients, like native apps or single-page apps", and "Instead of using a client secret, provide the code challenge when getting the authorization URL and the code verifier when authenticating a User" ([PKCE reference](https://workos.com/docs/reference/authkit/authentication/get-authorization-url/pkce)).
- Authorization URL: `GET https://api.workos.com/user_management/authorize` with `response_type=code`, `client_id`, `redirect_uri`, `provider=authkit`, `state`, `code_challenge`, and `code_challenge_method=S256`, which is "the only valid PKCE code challenge method" ([PKCE reference](https://workos.com/docs/reference/authkit/authentication/get-authorization-url/pkce), [SDK source](https://github.com/workos/workos-python/blob/main/src/workos/user_management/_resource.py)).
- Token exchange: `POST https://api.workos.com/user_management/authenticate` with `grant_type=authorization_code`, `client_id`, `code`, and `code_verifier`; `client_secret` is "Required when code_verifier is not present" and `code_verifier` is "required when the client secret is not present" ([authenticate with code](https://workos.com/docs/reference/authkit/authentication/code)).
- So `client_id` alone is enough on a device; a confidential server may send both the secret and the verifier, and the Python SDK does exactly that when it holds an API key ([SDK source](https://github.com/workos/workos-python/blob/main/src/workos/user_management/_resource.py)).
- The response carries `user`, `organization_id`, `access_token` ("A JWT containing information about the current session"), `refresh_token`, `authentication_method`, and optional `impersonator` and `oauth_tokens` ([authenticate with code](https://workos.com/docs/reference/authkit/authentication/code)).
- WorkOS's official Expo and Electron examples run the whole flow on the device with only a client id: `getAuthorizationUrlWithPKCE`, then `authenticateWithCode({ code, codeVerifier })` ([expo-authkit-example auth.ts](https://github.com/workos/expo-authkit-example/blob/main/src/lib/auth.ts), [electron-authkit-example auth.ts](https://github.com/workos/electron-authkit-example/blob/main/src/main/auth/auth.ts)).
- Python equivalents (all verified in the 10.5.0 source, sync and async):

```python
# Server-side broker (our API): verifier comes from the device, secret stays on the server.
url = client.user_management.get_authorization_url(
    provider="authkit",
    redirect_uri=redirect_uri,
    state=state,
    code_challenge=challenge,
    code_challenge_method="S256",
)
auth = await client.user_management.authenticate_with_code(code=code, code_verifier=verifier)
auth = await client.user_management.authenticate_with_refresh_token(refresh_token=rt)
# Also available: workos.pkce.PKCE().generate(), get_authorization_url_with_pkce(),
# authenticate_with_code_pkce(), workos.public_client.create_public_client(client_id=...).
```

## 2. Redirect URI rules

- Redirect URIs must be pre-registered on the application's Redirects tab; at least one must be the default ([Redirect URIs](https://workos.com/docs/sso/redirect-uris), checked 2026-09-26).
- Production forbids `http` and `localhost`; sandbox allows both ([Redirect URIs](https://workos.com/docs/sso/redirect-uris)).
- Loopback: "Production environments enforce HTTPS and prohibit `localhost`. The sole exception is `http://127.0.0.1` for native clients, per RFC 8252" ([WorkOS blog, 2026-03-27](https://workos.com/blog/redirect-uris-for-local-staging-and-production)).
- Port wildcard: "a wildcard may be used in place of the port number", "strictly limited to `localhost` and loopback IP addresses (e.g., `127.0.0.1`)" to support RFC 8252 ([Redirect URIs](https://workos.com/docs/sso/redirect-uris)).
- This matches RFC 8252 7.3, where the server "MUST allow any port to be specified at the time of the request for loopback IP redirect URIs" ([RFC 8252](https://www.rfc-editor.org/rfc/rfc8252#section-7.3)).
- Whether production accepts `http://127.0.0.1:*/callback` as one wildcard entry is implied by the two sources above but not stated in one sentence (unverified; test in the production environment in M0).
- Custom schemes: WorkOS examples register `workos-authkit-example://callback` and `workos-auth://callback` ([Expo example README](https://github.com/workos/expo-authkit-example), [Electron example](https://github.com/workos/electron-authkit-example/blob/main/src/main/auth/auth.ts)); the docs do not state whether production accepts them (unverified).
- https App Links on our own domain are ordinary https redirect URIs and are allowed in production ([Redirect URIs](https://workos.com/docs/sso/redirect-uris)).
- Subdomain wildcards: one per URL, leftmost label only, never on public suffix domains, never as the default ([Redirect URIs](https://workos.com/docs/sso/redirect-uris)).
- Per environment: sandbox and production are separate environments with their own API keys, client ids and redirect lists ([WorkOS blog](https://workos.com/blog/redirect-uris-for-local-staging-and-production)); the SDK can manage them via `list_redirect_uris` and `create_redirect_uri` ([SDK source](https://github.com/workos/workos-python/blob/main/src/workos/user_management/_resource.py)).
- Proposed registration: sandbox gets `http://localhost:*/auth/callback` (web dev), `http://127.0.0.1:*/callback` and `app.pasakha.dev:/oauth/callback`; production gets `https://<web>/auth/callback`, `http://127.0.0.1:*/callback` and `app.pasakha:/oauth/callback` (scheme names are placeholders until the domain is bought).

## 3. Tokens, verification, refresh, and where tokens live

- The access token is a JWT with `sub` (WorkOS user id), `sid` (session id), `iss` (`https://api.workos.com/` or the custom auth domain), `org_id`, `role`, `permissions`, `exp` and `iat` ([Sessions](https://workos.com/docs/authkit/sessions)).
- No `aud` claim is documented and the SDK decodes with `verify_aud: False`, `algorithms=["RS256"]` and an optional issuer check added in 10.4.0 ([session.py](https://github.com/workos/workos-python/blob/main/src/workos/session.py), [v10.4.0 release](https://github.com/workos/workos-python/releases/tag/v10.4.0)); whether tokens carry a client id claim is unverified.
- JWKS: `https://api.workos.com/sso/jwks/<client_id>` ([Sessions](https://workos.com/docs/authkit/sessions)); the SDK returns it via `user_management.get_jwks_url()` since 6.2.0 ([v6.2.0 release](https://github.com/workos/workos-python/releases/tag/v6.2.0)).
- Defaults: "AuthKit's defaults are 7 days for refresh tokens and 5 minutes for access tokens" ([WorkOS blog, 2026-08-18](https://workos.com/blog/session-lifetime-security-control), checked 2026-09-26).
- Dashboard settings per application: maximum session length, access token duration, and an inactivity timeout that ends the session "if a refresh has not occurred in this length of time" ([Sessions](https://workos.com/docs/authkit/sessions)).
- Rotation: each refresh returns a new access and refresh token "and the refresh token you sent is retired"; replaying the old one within 30 seconds returns the same rotated tokens, after that it fails with `invalid_grant` ([Session resilience](https://workos.com/docs/authkit/session-resilience)).
- Can a device refresh directly with only `client_id`? The official Expo and Electron examples do exactly that ([expo auth.ts](https://github.com/workos/expo-authkit-example/blob/main/src/lib/auth.ts), [electron auth.ts](https://github.com/workos/electron-authkit-example/blob/main/src/main/auth/auth.ts)), and the SDK model says the secret "May be omitted by public clients" ([model source](https://github.com/workos/workos-python/blob/main/src/workos/user_management/models/refresh_token_session_authenticate_request.py)).
- The refresh reference page still lists `client_secret` as required ([refresh token reference](https://workos.com/docs/reference/authkit/authentication/refresh-token)), so direct device refresh is supported in practice but documented inconsistently (unverified until tested).
- Verification in Python: `jwt.PyJWKClient(jwks_url)` caches the key set for 300 seconds by default and is synchronous (urllib), so call it off the event loop as IdeaBin does ([pyjwt jwks_client.py](https://github.com/jpadilla/pyjwt/blob/master/jwt/jwks_client.py)); PyJWT is 2.15.0, MIT ([PyPI](https://pypi.org/pypi/pyjwt/json)).
- Verify with `jwt.decode(token, key, algorithms=["RS256"], issuer=ISSUER, options={"require": ["exp", "iat", "sub", "sid"]}, leeway=10)`; never accept `none` or HS256.

### Architecture options for native

- A. Device talks to WorkOS directly (WorkOS examples): simplest client, but every client embeds WorkOS specifics and the Expo path needs `@workos-inc/node` plus the `react-native-quick-crypto` polyfill ([Expo example README](https://github.com/workos/expo-authkit-example)).
- B. Our API brokers the exchange and refresh but returns WorkOS tokens to the device and stores none: one Python integration, server hook at sign-in, refresh refused for deleted accounts, no polyfill on device.
- C. Our API exchanges the code and mints its own session tokens: full control, but we rebuild rotation, reuse detection and revocation that WorkOS already provides, plus a token table.
- Recommendation: B.
- Reasons: ADR 0016 requires auth behind one backend module so the provider can be replaced, and with B the clients only know our endpoints and a browser URL; the API stays stateless; our per-request identity lookup (already needed to set `app.user_id` for RLS) cuts off a deleted account immediately, which covers the 5-minute access token window.

## 4. Logout, revocation, account deletion

- Revoke: `POST /user_management/sessions/revoke` with `session_id` taken from the `sid` claim; needs the API key, so it runs on our API ([revoke session](https://workos.com/docs/reference/authkit/session/revoke)).
- Browser logout: `GET /user_management/sessions/logout?session_id=...&return_to=...` must be opened in the browser "to ensure the user's session ends at WorkOS"; `return_to` must be a registered Sign-out URI ([Sessions](https://workos.com/docs/authkit/sessions), [logout reference](https://workos.com/docs/reference/authkit/logout)).
- Whether revoke also clears the hosted AuthKit browser cookie, and whether already-issued access tokens are invalidated, is not documented (unverified); assume access tokens stay valid until `exp`.
- If a fresh login must be forced after logout, `max_age=0` "forces re-authentication" on the authorize URL ([SDK source](https://github.com/workos/workos-python/blob/main/src/workos/user_management/_resource.py)).
- Sign out everywhere: `list_sessions(user_id)` then `revoke_session` for each ([SDK source](https://github.com/workos/workos-python/blob/main/src/workos/user_management/_resource.py)).
- Delete user: `DELETE /user_management/users/{id}` "Permanently deletes a user in the current environment. It cannot be undone" ([delete user](https://workos.com/docs/reference/authkit/user/delete)); SDK `delete_user(id)`.
- WorkOS emits `user.deleted`, `session.created` and `session.revoked` events ([SDK event types](https://github.com/workos/workos-python/tree/main/src/workos)); handling `user.deleted` lets a dashboard deletion also shred our side.
- Order for our delete: shred keys and delete local rows first (the user-facing promise in ADR 0017), then call WorkOS `delete_user` with retry from an outbox, because a WorkOS outage must not keep plaintext readable.

## 5. The `workos` Python SDK

- Latest: 10.5.0, uploaded 2026-09-24, MIT, `requires_python >=3.10`, deps `cryptography~=50.0`, `httpx2~=2.13`, `pyjwt~=2.12` ([PyPI JSON](https://pypi.org/pypi/workos/json), [repo](https://github.com/workos/workos-python), [pyproject](https://github.com/workos/workos-python/blob/main/pyproject.toml)).
- MIT passes the ADR 0014 license gate ([ADR 0014](../adr/0014-dependency-license-policy.md)).
- Async: `AsyncWorkOSClient` with `AsyncUserManagement`, including `authenticate_with_code_pkce`; `load_sealed_session().authenticate()` stays synchronous ([SDK source](https://github.com/workos/workos-python/blob/main/src/workos/user_management/_resource.py)).
- PKCE surface: `workos.pkce.PKCE` (`generate`, `generate_code_verifier`, `generate_code_challenge`), `get_authorization_url(code_challenge=..., code_challenge_method="S256")`, `get_authorization_url_with_pkce()` returning url, state and verifier, `authenticate_with_code(code_verifier=...)`, `authenticate_with_code_pkce()`, and `create_public_client(client_id=...)` ([pkce.py](https://github.com/workos/workos-python/blob/main/src/workos/pkce.py), [public_client.py](https://github.com/workos/workos-python/blob/main/src/workos/public_client.py)).
- 2026 changes ([releases](https://github.com/workos/workos-python/releases)):
  - 6.0.0 (2026-04-13): SDK regenerated from the OpenAPI spec, Python 3.10+, new sync and async clients, top-level imports.
  - 6.0.3: Radar context forwarded from `authenticate_with_code_pkce`; 6.2.0: `get_jwks_url` helper.
  - 7.0.0 to 10.0.0 (May to July): breaking regenerations, mostly outside AuthKit; 8.2.0 fixed a `Session.refresh()` KeyError.
  - 10.0.1: `client_id` honored in the PKCE authorization URL; 10.1.1: cryptography bump for CVE-2026-69247.
  - 10.4.0 (2026-09-18): optional `jwt_issuer` check and httpx2 as default HTTP client.
- Pin `workos>=10.5,<11` and read release notes on every bump; IdeaBin pins `workos>=10.4`.

## 6. Pricing and Nepal

- AuthKit: first 1M MAU free, then USD 2,500 per month per additional 1M; a MAU is a user who signs up, signs in or updates a profile in a calendar month ([pricing](https://workos.com/pricing), checked 2026-09-26).
- Custom auth domain: USD 99 per month; Radar: first 1,000 checks free, then USD 100 per 50K checks ([pricing](https://workos.com/pricing), checked 2026-09-26).
- The custom domain changes the token `iss`, so the issuer check must be configurable ([Sessions](https://workos.com/docs/authkit/sessions)).
- WorkOS terms (updated 2026-08-04) contain no export-control or country-restriction clause ([terms of service](https://workos.com/legal/terms-of-service)).
- Nepal is not under comprehensive US sanctions to our knowledge, and IdeaBin already uses WorkOS from Kathmandu (unverified against the OFAC list; low risk).
- Practical risk: paid add-ons need an international card from Nepal (unverified; stay on the free tier until then).

## 7. 18+ confirmation

- Hosted AuthKit customization covers domain, branding, languages and auth methods; no custom sign-up fields or consent checkboxes are documented ([Hosted UI](https://workos.com/docs/authkit/hosted-ui), [customization guide, 2026-08-04](https://workos.com/blog/customizing-authkit-flows)).
- Actions can only return a signed `Allow` or `Deny` with an optional error message, and deny when our endpoint is unreachable; they cannot collect input ([Actions](https://workos.com/docs/authkit/actions)).
- User `metadata` (string key-value) exists but is written by our API, not by the user in AuthKit ([SDK update_user](https://github.com/workos/workos-python/blob/main/src/workos/user_management/_resource.py)).
- Recommendation: our own screen right after first sign-in on every client ("I am 18 or older" plus links to terms and privacy), stored once in `users.adult_confirmed_at` (already modeled), and a server-side gate that returns 403 on every route except confirmation, profile, logout and delete until it is set.
- Keep our database as the single source of truth; do not mirror the flag into WorkOS metadata.

## 8. Security pitfalls

### Tauri (Windows, macOS) loopback

- Bind `127.0.0.1` on port 0, never `0.0.0.0`, and use the IP literal, not `localhost` (RFC 8252 8.3 says listen on loopback only and open the port only for the request) ([RFC 8252](https://www.rfc-editor.org/rfc/rfc8252#section-8.3)).
- `tauri-plugin-oauth` 2.1.0 (MIT OR Apache-2.0) binds `127.0.0.1:0` and warns "Because of the unprotected localhost port, you must verify the URL in the handler function" ([source](https://github.com/FabianLars/tauri-plugin-oauth/blob/main/src/lib.rs), [crates.io](https://crates.io/crates/tauri-plugin-oauth)).
- Any local process can hit that port; reject any callback whose `state` does not match, accept exactly one callback, then close the listener, with a 5-minute timeout.
- Keep the flow in Rust: never emit the callback URL or tokens to the webview; the exchange goes Rust to our API.
- Open the system browser (tauri-plugin-opener), never a Tauri webview window (RFC 8252 section 8.12).
- Store the refresh token in the OS credential store via the `keyring` crate 4.2.0 (MIT OR Apache-2.0) ([crates.io](https://crates.io/crates/keyring)), not in webview storage.
- If deep links replace loopback later: "The user could trigger a fake deep link manually" and on macOS they only work for apps installed in `/Applications` ([Tauri deep linking](https://v2.tauri.app/plugin/deep-linking/)); multiple apps can typically register the same scheme ([RFC 8252 8.1](https://www.rfc-editor.org/rfc/rfc8252#section-8.1)), and PKCE limits the damage.
- The callback page must be static and must not reflect query parameters.

### Expo (Android)

- Expo Go cannot receive custom-scheme OAuth callbacks; a development build is required ([Expo example README](https://github.com/workos/expo-authkit-example)).
- Use `expo-auth-session` `AuthRequest` (PKCE on by default, `state` generated and checked) with `expo-web-browser` Custom Tabs ([AuthSession](https://docs.expo.dev/versions/latest/sdk/auth-session/), [WebBrowser](https://docs.expo.dev/versions/latest/sdk/webbrowser/)); current Expo SDK is 57.
- WorkOS's Expo example does not check `state`; do not copy that part ([expo auth.ts](https://github.com/workos/expo-authkit-example/blob/main/src/lib/auth.ts)).
- App Links through `openAuthSessionAsync` have open reports of no result returning and the browser staying open ([expo#19708](https://github.com/expo/expo/issues/19708)), plus a redirect bug when the IdP is an installed app ([expo#27500](https://github.com/expo/expo/issues/27500)).
- So start with a reverse-domain private-use scheme (RFC 8252 7.1) and treat App Links as a later upgrade; this reverses ADR 0016's Android order and needs an ADR amendment.
- Another app can claim the same scheme; PKCE makes an intercepted code useless without the verifier ([RFC 8252 8.1](https://www.rfc-editor.org/rfc/rfc8252#section-8.1)).
- Tokens go in `expo-secure-store` (SharedPreferences encrypted with the Android Keystore), which is wiped on uninstall; exclude its entries from Android Auto Backup, as the docs require ([SecureStore](https://docs.expo.dev/versions/latest/sdk/securestore/)).
- "Never put any secret keys inside your application code" ([AuthSession](https://docs.expo.dev/versions/latest/sdk/auth-session/)); the app never sees the WorkOS API key.
- Run one refresh at a time per device; the 30-second grace absorbs races and retries ([Session resilience](https://workos.com/docs/authkit/session-resilience)).

### Server

- Pin the algorithm to RS256 and check `iss`, `exp` and presence of `sub` and `sid`; the JWKS is per client id, which binds tokens to our environment.
- Validate each native `redirect_uri` against a per-platform allowlist before building the authorize URL, and reject look-alikes such as `http://127.0.0.1.evil.com/` and `http://127.0.0.1@evil.com/`.
- Never log codes, verifiers or tokens; redact them in Logfire spans.

## 9. Recommended design

### Endpoints (FastAPI, all under `/v1/auth` unless noted)

- `GET /web/login` and `GET /web/callback`: the IdeaBin pattern (sealed Fernet cookie) plus PKCE; the verifier and `state` sit in a short-lived signed cookie.
- `POST /native/authorize` `{platform, redirect_uri, code_challenge, state}` returns `{url}` after checking the redirect allowlist.
- `POST /native/token` `{code, code_verifier, platform, device_id}` calls `authenticate_with_code(code, code_verifier)`, runs `account_for_identity("workos", sub)`, upserts the device, and returns `{access_token, refresh_token, expires_at, adult_confirmed}`.
- `POST /native/refresh` `{refresh_token}` calls `authenticate_with_refresh_token`, returns 401 if the identity no longer exists or WorkOS says `invalid_grant`.
- `POST /logout` (bearer or cookie) calls `revoke_session(sid)`; `POST /logout-all` revokes every listed session.
- `POST /v1/me/adult-confirmation` calls `confirm_adult`; `DELETE /v1/me` shreds keys, deletes rows, then deletes the WorkOS user via an outbox.
- `POST /v1/webhooks/workos` handles `user.deleted` (verify the signature).

### Token flow per client

- Web: browser to `/web/login`, AuthKit, `/web/callback`, sealed httpOnly cookie; the API refreshes in place as in IdeaBin.
- Android: generate PKCE and `state` on device, `/native/authorize`, Custom Tabs, scheme callback, check `state`, `/native/token`, store tokens in SecureStore, send `Authorization: Bearer` to the API, refresh via `/native/refresh` near `exp`.
- Windows and macOS: Rust starts the loopback listener, `/native/authorize` with `http://127.0.0.1:<port>/callback`, system browser, one callback, check `state`, `/native/token`, tokens in the OS keychain.

### What our API stores

- `users` (`id`, `created_at`, `adult_confirmed_at`), `identities` (`provider="workos"`, `subject=sub`), `devices` (`platform`, `last_seen_at`); these match the models already in `pa_sakha_core.db`.
- No access tokens, refresh tokens, codes, verifiers or WorkOS session ids; no email until a feature needs it.
- Session settings to set in the dashboard (proposal): access token 5 minutes, inactivity timeout 30 days, maximum session length 90 days.

### Tests to write

- JWT verifier with a local RSA key and fake JWKS: valid, expired, wrong `iss`, HS256 or `none`, unknown `kid`, tampered payload, missing `sid`.
- Redirect allowlist: accepts registered scheme and `127.0.0.1` on any port; rejects `localhost` in production, `0.0.0.0`, other hosts, userinfo and suffix tricks.
- `/native/token` with a mocked WorkOS transport: sends `code_verifier`, creates the account once under concurrent first sign-ins, returns `adult_confirmed=false`.
- `/native/refresh`: returns rotated tokens; 401 after account deletion; 401 on `invalid_grant`.
- Adult gate: every protected route returns 403 until confirmation; confirmation keeps the first timestamp.
- Deletion: an old but unexpired access token gets 401 right after `DELETE /v1/me`; WorkOS `delete_user` is retried until it succeeds.
- Logout calls `revoke_session` with the token's `sid`.
- Client tests: Tauri handler rejects a wrong `state`, binds loopback only and closes after one callback; Expo flow rejects a `state` mismatch.
- One-time manual checks in the WorkOS production environment before launch: custom scheme and `http://127.0.0.1:*/callback` accepted, device refresh with `client_id` only, and revoke behavior on the AuthKit browser cookie.
