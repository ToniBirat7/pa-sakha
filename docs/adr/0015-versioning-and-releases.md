# 0015. Versioning and releases

- Status: Accepted
- Date: 2026-09-25
- Deciders: founder

## Context

The monorepo will ship several independently released artifacts: Android app, Windows app, web app, API, voice service.
Store releases (Play, Microsoft Store) need monotonically increasing versions; server deploys need traceability.

## Decision

- Conventional Commits on `main`; squash-merge PRs.
- Before product code: repository-level tags `v0.x.y` mark research and planning baselines (GitHub Releases, notes written by hand).
- Once a component ships: per-component SemVer tags (`android-v1.2.0`, `desktop-v1.2.0`, `api-v1.2.0`) managed by release-please in manifest mode, which also owns the generated changelogs.
- Clients report their version to the API; the API supports the current and previous minor client versions.
- Release channels: internal, closed beta, production for Android; beta and stable for desktop auto-update.

## Consequences

- release-please setup lands with the first shippable component, not before.
- Generated changelogs are never edited by hand.
