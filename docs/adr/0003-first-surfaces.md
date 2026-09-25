# 0003. First surfaces: Android app and Windows desktop widget, plus a web companion

- Status: Accepted
- Date: 2026-09-25
- Deciders: founder

## Context

Android is 74.5% of mobile in Nepal and 92.8% in India; Windows is 77% of desktops in Nepal ([05 TL;DR](../research/05-voice-and-clients.md)).
The founder's vision (floating widget, hotkey, wake word, active-window context) is only technically clean on desktop; iOS forbids third-party always-on wake words ([05 section 3.2](../research/05-voice-and-clients.md)).
The business report argues for one mobile surface until 30-day retention is proven ([08 section 9.4](../research/08-business-and-gtm.md)).
The global English launch (ADR 0002) will want iOS, which Expo can produce from the same code.

## Options considered

1. One mobile app first (Expo), desktop after retention is proven.
2. Android and Windows desktop in parallel, web companion.
3. Desktop widget first.

## Decision

Option 2.
- Android (Expo) and Windows (Tauri) are built in parallel on one shared TypeScript core and one API.
- A web app covers onboarding, "What Sakha knows", export, settings and billing on every platform.
- Order after that: macOS (same Tauri code), iOS (same Expo code, App Intents instead of wake word), Linux X11 best-effort, browser extension.

## Consequences

- Two native shells before product-market fit: the shared core, generated API client and one design system are mandatory to keep the cost down.
- Both shells stay thin; all product logic lives in the API and agent.
- Retention gates still apply: the go/no-go for expansion is measured on whichever surface users adopt ([implementation plan](../plan/implementation-plan.md)).
- Windows code signing from Nepal is a blocker to solve early ([05 section 5.4](../research/05-voice-and-clients.md)).
