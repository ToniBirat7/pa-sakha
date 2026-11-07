"""The page a person types their invitation code into (ADR 0039).

The apps open it in the system browser as they would AuthKit's page; it posts back to the API,
which sends the browser on to the app with a grant. Plain HTML in the Aurora palette
(docs/product/design-system.md), nothing fetched from anywhere, and a policy that lets it run
no script and sit in no frame.
"""

from html import escape

CSP = (
    "default-src 'none'; style-src 'unsafe-inline'; form-action 'self' app.pasakha: "
    "http://127.0.0.1:* http://localhost:*; frame-ancestors 'none'; base-uri 'none'"
)

_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="color-scheme" content="light dark">
<meta name="referrer" content="no-referrer">
<title>Sign in to Sakha</title>
<style>
:root {{
  --bg: #FBF8F4; --surface: #FFFFFF; --text: #1B1622; --muted: #5E5668; --border: #E7DFD6;
  --accent: #9A4A1F; --fill: #F4B23E; --fill-end: #F28C7A; --on-fill: #241306;
  --danger: #A8322A; --danger-soft: #FAE3DF; --glow-a: #F4B23E38; --glow-b: #8EC5EA4D;
}}
@media (prefers-color-scheme: dark) {{
  :root {{
    --bg: #110E1A; --surface: #1A1626; --text: #F1ECF6; --muted: #A9A1B8; --border: #332C45;
    --accent: #F6C06A; --on-fill: #1E1206; --danger: #F4978A; --danger-soft: #3D2226;
    --glow-a: #F28C7A2E; --glow-b: #6C5CE740;
  }}
}}
* {{ box-sizing: border-box; }}
html, body {{ height: 100%; }}
body {{
  margin: 0; background: var(--bg); color: var(--text);
  font: 16px/1.5 system-ui, -apple-system, "Segoe UI", Roboto, "Noto Sans", sans-serif;
  background-image: radial-gradient(60vmax 60vmax at 100% 0%, var(--glow-a), transparent 70%),
    radial-gradient(60vmax 60vmax at 0% 100%, var(--glow-b), transparent 70%);
  background-attachment: fixed;
  display: grid; place-items: center;
  padding: max(24px, env(safe-area-inset-top)) max(20px, env(safe-area-inset-right))
    max(24px, env(safe-area-inset-bottom)) max(20px, env(safe-area-inset-left));
}}
main {{
  width: 100%; max-width: 400px; background: var(--surface); border: 1px solid var(--border);
  border-radius: 20px; padding: 32px 24px 28px; display: grid; gap: 20px;
}}
.mark {{ font-size: 15px; font-weight: 700; letter-spacing: 0.08em; color: var(--accent); }}
h1 {{ margin: 0; font-size: 24px; line-height: 1.25; text-wrap: balance; }}
p {{ margin: 0; color: var(--muted); }}
label {{ display: grid; gap: 8px; font-weight: 600; font-size: 15px; }}
input {{
  width: 100%; font: 600 22px/1 ui-monospace, "JetBrains Mono", "Cascadia Mono", monospace;
  letter-spacing: 0.12em; text-transform: uppercase; text-align: center;
  padding: 16px 12px; border-radius: 14px; border: 1px solid var(--border);
  background: var(--bg); color: var(--text);
}}
input:focus {{ outline: 3px solid var(--accent); outline-offset: 2px; }}
button {{
  width: 100%; min-height: 52px; border: 0; border-radius: 999px; cursor: pointer;
  font-family: inherit; font-size: 17px; font-weight: 600; color: var(--on-fill);
  background: linear-gradient(90deg, var(--fill), var(--fill-end));
}}
button:focus-visible {{ outline: 3px solid var(--accent); outline-offset: 3px; }}
.error {{
  color: var(--danger); background: var(--danger-soft); border-radius: 12px; padding: 12px 14px;
}}
small {{ color: var(--muted); font-size: 14px; }}
</style>
</head>
<body>
<main>
  <div class="mark">SAKHA</div>
  <h1>Enter your invitation code</h1>
  <p>Sakha is open to invited people while it is tested.
    The code is in the message you were sent.</p>
  {error}
  <form method="post" action="{action}">
    <input type="hidden" name="redirect_uri" value="{redirect_uri}">
    <input type="hidden" name="code_challenge" value="{code_challenge}">
    <input type="hidden" name="state" value="{state}">
    <label for="code">Invitation code
      <input id="code" name="code" required autocomplete="one-time-code"
        autocapitalize="characters" spellcheck="false" inputmode="text" maxlength="20"
        placeholder="XXXX-XXXX-XXXX" value="{typed}" autofocus>
    </label>
    <div style="height: 16px"></div>
    <button type="submit">Continue</button>
  </form>
  <small>No code? Ask the person who invited you. A code works once, for seven days.</small>
</main>
</body>
</html>
"""

WRONG = (
    '<p class="error" role="alert">That code is not right, or it was used or has expired. '
    "Check it, or ask for a new one.</p>"
)


def render(
    *, action: str, redirect_uri: str, code_challenge: str, state: str, typed: str = "",
    wrong: bool = False,
) -> str:  # fmt: skip
    return _PAGE.format(
        action=escape(action),
        redirect_uri=escape(redirect_uri),
        code_challenge=escape(code_challenge),
        state=escape(state),
        typed=escape(typed[:20]),
        error=WRONG if wrong else "",
    )
