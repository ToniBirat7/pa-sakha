# 33. Tailscale on Android release builds, and Groq rate limit accounting

Researched for task A2, 2026-10-29.
Every external fact below carries a check date and a source URL.
This report covers two operational blockers for daily phone use and LLM routing:
1. Connecting an Android release build to the API on the founder's laptop over Tailscale.
2. The exact rate limit accounting on Groq: organization versus model scope.

## 1. Android release build reaching the laptop over Tailscale

### The defect: release builds reject cleartext HTTP

In Android 9 (API level 28) and higher, cleartext HTTP (`http://`) traffic is disabled by default in release builds ([Android Developers, Network Security Config](https://developer.android.com/privacy-and-security/security-config), checked 2026-10-29).
React Native and Expo debug builds automatically permit cleartext traffic to support Metro bundlers and local debugging via a debug manifest overlay.
In a release APK built with `./gradlew assembleRelease`, `AndroidManifest.xml` enforces the platform default (`android:usesCleartextTraffic="false"`).
When an Android release build makes a network call to the laptop's Tailscale IPv4 address (`http://100.x.y.z:8000`), the connection is blocked immediately at the operating system layer:
`java.io.IOException: Cleartext HTTP traffic to 100.x.y.z not permitted`.

### Approach A: Expo 57 cleartext setting (`expo-build-properties`)

Expo 57 supports setting `android:usesCleartextTraffic` via the `expo-build-properties` config plugin ([Expo Documentation, Build Properties](https://docs.expo.dev/versions/v57.0.0/sdk/build-properties/), checked 2026-10-29).
In `apps/mobile/app.json`:

```json
{
  "expo": {
    "plugins": [
      [
        "expo-build-properties",
        {
          "android": {
            "usesCleartextTraffic": true
          }
        }
      ]
    ]
  }
}
```

Running `pnpm exec expo prebuild --platform android` injects `android:usesCleartextTraffic="true"` into the `<application>` element of `android/app/src/main/AndroidManifest.xml`.
This permits plain HTTP requests from the release build to any destination.

Limitations of Approach A:
- The permission is global across the entire application, allowing cleartext HTTP to any host or port.
- Android Network Security Config `<domain>` tags require fully qualified hostnames and do not accept IP address CIDR masks such as `100.64.0.0/10` ([Android Developers, Network Security Config](https://developer.android.com/privacy-and-security/security-config), checked 2026-10-29).
- Hardcoding a single node's IP address (`100.x.y.z`) in XML breaks portability across devices and tailnets.
- Cleartext HTTP provides no transport encryption, exposing bearer tokens and decrypted content to interception if the device leaves the encrypted tailnet tunnel.

### Approach B: `tailscale serve` over HTTPS (recommended)

`tailscale serve` exposes a local service running on the laptop to other devices on the same tailnet over HTTPS ([Tailscale Documentation, Tailscale Serve](https://tailscale.com/kb/1312/serve), checked 2026-10-29).
Tailscale provisions and automatically renews public Let's Encrypt TLS certificates for the node's MagicDNS domain ([Tailscale Documentation, Enabling HTTPS](https://tailscale.com/kb/1153/enabling-https), checked 2026-10-29).
Because Let's Encrypt root certificates exist in the Android system trust store, Android release builds accept connections to the MagicDNS domain without any custom certificate configuration or cleartext flags.

On this machine, Tailscale is running and assigned MagicDNS name `<machine>.<tailnet>.ts.net` (`tailscale status --json`, checked 2026-10-29).
HTTPS certificates are turned on once for the tailnet, on the DNS page of the admin console under "HTTPS Certificates" (same source).
To publish port 8000 over HTTPS within the tailnet:

```sh
tailscale serve 8000
```

Corrected by the writer on 2026-10-30: the report first gave `tailscale serve --bg 8000`; `--bg` keeps the configuration in Tailscale until `tailscale serve reset` (`tailscale serve --help`, checked 2026-10-30), which the project's rule that nothing starts at boot does not allow, so the foreground form is used and Ctrl-C ends it with the API.
The API itself stays on 127.0.0.1, so the dev sign-in's listening check (`pa_sakha_api.__main__`) is unchanged.

This proxies incoming HTTPS traffic on `https://<machine>.<tailnet>.ts.net/` to `http://127.0.0.1:8000`.
To build the release APK for daily phone use:

```sh
CI=1 EXPO_PUBLIC_PA_SAKHA_API=https://<machine>.<tailnet>.ts.net pnpm exec expo prebuild --platform android --no-install
cd android && ./gradlew assembleRelease
```

Advantages of Approach B:
- No modification to `apps/mobile/app.json` or `AndroidManifest.xml`.
- Standard Android TLS verification with no cleartext exceptions.
- Traffic remains encrypted end-to-end between the phone and laptop.
- The service runs only while the foreground command runs, so nothing is left to start at boot.

## 2. Groq daily rate limit accounting: organization versus model scope

### The question

In `CLAUDE.md:54` the project notes:
`Groq's daily cap is per organization and it is the app's only non-training route.`
The routing design needed to resolve whether Groq's daily request and token limits apply globally across all models in an organization, or whether each model has an independent daily budget.

### The rule on Groq: limits are per organization AND per model

According to Groq's official rate limit documentation ([GroqCloud Documentation, Rate Limits](https://console.groq.com/docs/rate-limits), checked 2026-10-29):

1. **Organization-level quota sharing:**
Rate limits are enforced at the **organization level**, not per API key or per user account ([GroqCloud Documentation, Rate Limits](https://console.groq.com/docs/rate-limits), checked 2026-10-29).
Multiple API keys created within the same Groq organization share a single rate limit pool.
Generating additional API keys within one organization does not multiply daily requests or tokens.
To increase capacity for the same model, keys must belong to separate Groq organizations.

2. **Per-model quota isolation:**
Rate limit ceilings are tracked and enforced **per model** ([GroqCloud Documentation, Rate Limits](https://console.groq.com/docs/rate-limits), checked 2026-10-29).
Each model has separate thresholds for:
- Requests Per Day (RPD)
- Tokens Per Day (TPD)
- Requests Per Minute (RPM)
- Tokens Per Minute (TPM)
Consuming requests or tokens on one model (such as `llama-3.1-8b-instant`) does not deduct from the daily allowance of another model (such as `llama-3.3-70b-versatile`).

3. **Prompt caching deduction:**
On models that support prompt caching, cached tokens do not count toward rate limits ([GroqCloud Documentation, Rate Limits](https://console.groq.com/docs/rate-limits), checked 2026-10-29).

4. **Dynamic header inspection:**
Groq returns remaining rate limit quotas on every response header:
- `x-ratelimit-remaining-requests`
- `x-ratelimit-remaining-tokens`
- `x-ratelimit-reset-requests`
- `x-ratelimit-reset-tokens`
These headers allow the router (`pa_sakha_core.llm.router`) to detect quota exhaustion per model in real time before encountering HTTP 429 errors.

### Implications for `pa-sakha`

- `CLAUDE.md:54` should clarify that multiple keys in one Groq organization share limits, but different models on Groq have distinct daily budgets.
- The router in `pa_sakha_core.llm.router` can safely fail over across distinct Groq models within the same tier when one model hits its RPD or TPD limit.
- The daily spending caps in `pa_sakha_core/llm/models.free.toml` should specify caps per model rather than assuming one shared daily bucket across the whole Groq provider.
- Expanding the key pool for a single model requires keys from separate Groq organizations.
