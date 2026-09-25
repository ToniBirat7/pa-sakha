# 0008. Clients: Expo React Native, Tauri v2 with React, React web, one TypeScript core

- Status: Accepted
- Date: 2026-09-25
- Deciders: founder

## Context

ADR 0003 ships Android and Windows first, then macOS and iOS.
Expo covers widgets, Live Activities and foreground services; LiveKit supports Expo ([05 section 6](../research/05-voice-and-clients.md)).
Tauri v2 gives a small always-on-top widget with a global shortcut; webview audio is unreliable, so audio belongs in Rust; a Tauri 3 alpha started 2026-09-13 ([02 section 7](../research/02-open-source.md)).
Svelte (Antigravity) would block code sharing with React Native.

## Options considered

1. Expo + Tauri (React) + React web, shared TypeScript core.
2. Flutter everywhere.
3. Native per platform (Kotlin, Swift, WinUI).
4. Electron for desktop.

## Decision

Option 1.
- `packages/ts-core`: generated API client, domain types, sync state; `packages/ui`: design tokens and shared components.
- Android: Expo with native modules for the microphone foreground service, wake word, assistant role (`VoiceInteractionService`), widget and quick settings tile.
- Windows: Tauri v2 + React; Rust handles audio (LiveKit Rust SDK), hotkey, wake word, non-activating panel shims.
- Flutter is the mobile fallback; Electron is the desktop fallback if Tauri audio or overlay issues block.

## Consequences

- Native code is unavoidable on both shells for audio and wake word; keep it in small, tested modules.
- Budget a Tauri 3 migration in year one.
- Linux Wayland overlays and global hotkeys are best-effort.
