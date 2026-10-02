# 0031. Client software: one "needs you" inbox, our own card types, push that only wakes

- Status: Accepted (2026-10-02, [A-42](../plan/open-questions.md))
- Date: 2026-10-01
- Deciders: founder
- Refines: [0003](0003-first-surfaces.md), [0008](0008-client-stack.md)

## Context

The founder asked for research and a plan for "the software in desktop, mobile and web and all", next to an assistant that asks questions the way Claude Code does (2026-10-01).
What was checked ([report 20](../research/20-client-software-2026.md), 2026-10-01, a delta on [report 05](../research/05-voice-and-clients.md)):

- The phone's notifications are scheduled on the device and the server holds no push token, so nothing the server raises (a question, an approval, a late answer) can reach a closed app or be cleared on another device (report 20 section 1).
- A high-priority Firebase message must show a notification ([Firebase](https://firebase.google.com/docs/cloud-messaging/android/message-priority)); Tauri's desktop notifications have no action buttons ([Tauri](https://v2.tauri.app/plugin/notification/)).
- The agent UI protocols are not for us yet: CopilotKit needs a Node runtime, A2UI is an early preview with no React or React Native renderer, MCP Apps are HTML in a frame (report 20 section 4).
  Pydantic AI's own UI adapters say approvals supplied by a client "are not an authorization boundary" ([Pydantic AI](https://pydantic.dev/docs/ai/integrations/ui/overview/)), which is why approvals stay in the Guard.
- Windows signing does not need a foreign entity: the Microsoft Store re-signs an MSIX package free, with no SmartScreen warning, worldwide ([Microsoft](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options), verified 2026-10-01); Azure Artifact Signing is closed to individuals outside the USA and Canada.
  Tauri has no MSIX bundler, so that package is built outside it with the updater off ([Tauri](https://v2.tauri.app/distribute/microsoft-store/)).
- Play asks for an in-app way to report an AI reply and for account deletion inside the app ([AI-generated content](https://support.google.com/googleplay/android-developer/answer/13985936), [account deletion](https://support.google.com/googleplay/android-developer/answer/10144311)); the Android app has neither.
- On-device models are flagship-only and do not cover Nepali; AppFunctions is still alpha (report 20 section 3.1).
- Products built on ambient capture of the screen or the room were shut or sued; the ones that grew keep context on demand (report 20 section 2.2).
- Apple is about a quarter of Nepal's mobile web traffic (StatCounter, September 2026, report 20); the web app is not installable.

## Options considered

1. Adopt an agent UI protocol and render server-described components: one schema, but immature renderers and a second runtime.
2. Keep typed cards generated from our OpenAPI schema, drawn natively on each client.
3. Per-client UI with no shared types: fastest per screen, drifts at once.

## Decision

Option 2, with these rules:

- One list of what needs the person: questions ([ADR 0028](0028-questions-instead-of-guesses.md)), approvals (ADR 0010) and facts to confirm, from one endpoint, with one badge on each client.
  A card is data, never markup; a client that meets a kind it does not know says where to open it.
- Which surface owns what: the pill owns capture and answering one question; the phone owns rituals, notifications and quick answers; the web owns review, goals, memory and connections.
  An approval for a send, share, purchase or delete is never given from a notification button or the pill: it is given with its arguments in view.
- The first answer wins on the server; another device that answers later is shown the stored answer.
- Push carries an opaque id and a generic line, never content; the client fetches the card with its own token; answering clears it on the person's other devices.
  Quiet hours and the nudge budget are applied on the server before sending.
- Captures and messages carry a client-made id and replay safely ([ADR 0030](0030-turn-state-that-survives.md)); the phone and the pill keep an unsent queue sealed with a device key.
  Approvals are never queued offline.
- Chat streams typed events (text, tool status, citation, card, done); the plain response stays.
- The web app becomes installable with Web Push: the iPhone client until an iOS app is justified.
- Context from the device is on demand only: no screen recording, no ambient audio, no reading other apps (ADR 0012, [ADR 0029](0029-context-sources-and-coverage-map.md)).

Build order: report 20 section 7.6.
Inside A-29 now: the question card everywhere and the inbox, streamed turns, client ids and the offline queue, and the Play gates.
After the brain gate: push, the installable web app, the Android share target for files, the Store package, the rest.

## Consequences

- No dependency on a UI protocol that may change; the cost is drawing each card three times.
- Push through Google, Apple and browser services is a new processor of metadata (that something happened, never what); the founder decides whether that is acceptable ([open questions](../plan/open-questions.md) Q-42).
- Q-3 (Windows signing) has a route that needs no entity; whether to take the Store route is still the founder's call.
- Unverified until a device or an account exists: delivery on Xiaomi and Samsung phones, iPhone Home Screen push, how an MSIX package behaves with autostart, the keychain and the global shortcut.

## Founder decisions (2026-10-02)

A-42: accepted.
Push only wakes the app and carries an id; Windows goes through the Microsoft Store as MSIX; an installable web app serves iPhone until Phase B is done.
The Android assistant role and reading the screen were not answered and stay undecided.
Source: [open questions](../plan/open-questions.md), Answered.
