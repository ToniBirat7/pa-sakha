# 0039. A closed beta from the founder's laptop: invite sign-in, the free keys for everyone with their consent, the APK sent by hand

- Status: Accepted (A-105, 2026-11-07)
- Date: 2026-11-07
- Deciders: founder
- Refines: [0016](0016-auth-workos-authkit.md) (a sign-in mode before WorkOS), [0022](0022-staging-on-ecs-fargate-with-opentofu.md) (a smaller shape before it), [0010](0010-agent-safety.md)

## Context

The founder asked on 2026-11-07 for Sakha to reach real users (A-104).
[Report 51](../research/51-the-way-to-real-users.md) found that Sakha signs in with `auth_mode=dev`, where whoever reaches the API is the founder; that the free Gemini keys every tier leans on ask for no personal information and train on what they get, with human reviewers; that the AWS shape of ADR 0022 costs about USD 143 a month against a dollar card capped near USD 500 a year (Q-12); and that Nepal's Privacy Act 2075 asks for consent after the person is fully told the purpose (s.23).

Options the founder was offered on 2026-11-07: the free keys for the founder alone (beta users on paid Gemini and Groq), as an opt-in per person, or for everyone; a VM in India or the laptop; Play's internal testing, Firebase App Distribution or the APK by hand; a billed Google project now or not yet.

## Decision

The founder chose (A-105): the free keys for everyone, the laptop as the host for now, the APK sent by hand, and no billing yet.
What makes that safe enough to open:

1. Sign-in by invitation (`auth_mode=invite`): the founder makes a one-time code with `python -m pa_sakha_core.beta invite`; the app's sign-in page asks for it, bound to the device's PKCE challenge like any OAuth code, and the device gets a random token the API keeps only as a hash and can revoke.
   Nobody signs up; `dev` is refused whenever the API is reachable from the internet.
2. Before anything is collected, each person reads what goes where (the free Google models may use what they say to improve Google's products and Google's reviewers may read it; the most personal things go only to a provider that keeps nothing) and accepts it; the version they accepted is stored, and nothing of theirs reaches a model before that.
3. The laptop's stack is reached through Tailscale Funnel on its tailnet name, which the APK already names, so the build the founder's phone runs is the one testers get.
   It runs only while the founder starts it: the rule that nothing starts at boot on the founder's machine stands.
4. Intimate turns still go only where nothing is kept, a provider's data still never reaches an endpoint that trains, and approvals, taint and the masker hold for every person.

## Consequences

- Testers can use Sakha only while the laptop is awake and the stack is up; the progress log records the hours it was down.
- Everyone shares the free keys' token bucket (about 60,000 tokens a minute, report 50) and Groq's two keys for intimate turns: a beta of about ten people, measured with `ops levels` before more are invited.
- Google's terms ask for no personal information on the free tier and its rate limits are per project; if Google acts on the 42 projects, every person's Sakha slows to Groq at once. Q-80 (a billed project) stays open for that day.
- Talk, on free keys, is open to everyone who accepted the notice (Q-76 answered by A-105).
- The move to a host of its own (report 51 section 4) and to WorkOS for open sign-up are later steps, with this mode kept for invitations.
