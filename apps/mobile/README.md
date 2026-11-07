# Sakha for Android (M3)

Expo 57 app on the shared TypeScript client (`@pa-sakha/ts-core`) and design tokens.
Unit tests and the JavaScript bundle need no Android SDK: `pnpm --filter @pa-sakha/mobile test` and `tools/check.sh mobile`.

## The Android toolchain on this machine

Everything (JDK 17, Android SDK 36 with build-tools 35 and 36, NDK 27.1, CMake 3.22.1, the emulator and its Android 36 image, the `sakha-36` virtual device, the Gradle cache and all native build output) lives in one folder on the Windows drive, so the main disk stays clean: `/run/media/tonibirat/EA1AD7931AD75AE1/pa-sakha-android` (about 18 GB).
Delete that folder to remove all of it; adb alone keeps its key in `~/.android` (a few kilobytes).

- `source /run/media/tonibirat/EA1AD7931AD75AE1/pa-sakha-android/env.sh` before any Android command; it sets `JAVA_HOME`, `ANDROID_HOME`, `GRADLE_USER_HOME` and friends to that folder.
- A Gradle init script there (`gradle/init.d/pa-sakha-build-dirs.gradle`) turns every module's `build` folder (the app and the libraries in `node_modules`) into a symlink to that drive and points CMake's staging folder there directly; without it one debug build writes about 12 GB into the repo.
- `react-native.config.js` keeps Reanimated, Worklets and Gesture Handler (optional peers of expo-router the app does not use) out of the native build.

## Run the app on a device

1. `docker compose -f infra/docker-compose.yml up -d` (Postgres), then from the repo root `.venv/bin/python services/api/tests/e2e_server.py --port 8011` (a fresh `pasakha_e2e` database, a fake sign-in page and a fake model).
2. Start the web app with `PA_SAKHA_API=http://127.0.0.1:8011 pnpm --filter @pa-sakha/web dev`; Calendar consent returns through its API proxy to the web settings page.
   From `apps/mobile`: `CI=1 EXPO_PUBLIC_PA_SAKHA_API=http://127.0.0.1:8011 pnpm exec expo start --port 8081` (Metro serves the JavaScript to the debug build).
3. A device: `emulator -avd sakha-36 -no-window -no-audio -no-boot-anim -no-snapshot -gpu swiftshader_indirect -memory 3072 &`, or a phone over USB with USB debugging on; `adb devices` lists it (an offline `emulator-5554` is another service's port 5555, ignore it).
4. `adb reverse tcp:8081 tcp:8081 && adb reverse tcp:8011 tcp:8011 && adb reverse tcp:5173 tcp:5173`: the app and browser then reach Metro, the API and web app on both phones and emulators.
5. Build and install: `CI=1 pnpm exec expo prebuild --platform android --no-install` (only after native dependencies or `app.json` change; `android/` is generated and not committed), then `cd android && ./gradlew assembleDebug` (about 20 minutes the first time, 3 to 5 after) and `adb install -r app/build/outputs/apk/debug/app-debug.apk`.
6. `scripts/droid.sh` drives the device from the shell: `tap "<text>"`, `type "<text>"`, `key 66`, `dump`, `shot <name>`.

## Release build for daily use

Turn on "HTTPS Certificates" once on the DNS page of the Tailscale admin console, and connect the phone and laptop to the same tailnet ([Tailscale HTTPS guide](https://tailscale.com/kb/1153/enabling-https), checked 2026-10-29).
Start the API on the laptop with `.venv/bin/python -m pa_sakha_api`; it stays on 127.0.0.1:8000.
In another terminal, run `tailscale serve 8000` in the foreground to expose `https://<machine>.<tailnet>.ts.net` to the tailnet ([Tailscale Serve](https://tailscale.com/kb/1312/serve), checked 2026-10-29).
Stop Serve with Ctrl-C when you stop the API.

From `apps/mobile`, build and install the APK with the Android toolchain named above:

```sh
source /run/media/tonibirat/EA1AD7931AD75AE1/pa-sakha-android/env.sh
export EXPO_PUBLIC_PA_SAKHA_API='https://<machine>.<tailnet>.ts.net'
source ~/.config/pa-sakha/upload-signing.env
CI=1 pnpm exec expo prebuild --platform android --no-install
(cd android && ./gradlew assembleRelease)
adb install -r android/app/build/outputs/apk/release/app-release.apk
```

The release bundle requires an HTTPS API URL and includes its JavaScript, so Metro and `adb reverse` are not needed for daily use away from the laptop.
A release build is signed with Sakha's own upload key (`plugins/withReleaseSigning.js`, ADR 0039), never the debug key, whose password is public: the keystore and its passwords live in `~/.config/pa-sakha` (mode 600, made once on 2026-11-07), and Gradle fails a release build that cannot read them.
Keep a copy of both files off the laptop: an APK signed with another key cannot install over one already on a phone, so a lost key means every tester uninstalls and starts again.
The first build signed this way does not install over a debug-signed one either; that phone uninstalls Sakha once (its account and memory are on the server and come back at sign-in).
For #111, measure 20 cold starts with Today holding items: before each launch run `adb shell am force-stop app.pasakha` and `adb logcat -c`, then run `adb shell am start -W -n app.pasakha/.MainActivity`.
Record `TotalTime` in milliseconds (or its absence) and whether the app crashed for each launch; `adb shell pidof app.pasakha` checks whether it is still running, and `adb logcat -d -s AndroidRuntime:E libc:F` shows crash evidence from that launch.
Report the crash count out of 20 and the recorded launch times to the writer.

## Quick capture from outside the app

`modules/quick-capture` is a local Expo module (Kotlin, autolinked from `modules/`): a share target for plain text and a quick settings tile.
Both put what arrived in memory and open Sakha with a plain launch intent, so reopening from Recents never replays a share; Today puts shared text in the box for the person to check and send, and the tile focuses the box.
On a device: `adb shell am start -a android.intent.action.SEND -t text/plain --es android.intent.extra.TEXT "'some text'"` opens the share chooser, and `adb shell cmd statusbar add-tile app.pasakha/app.pasakha.capture.CaptureTileService` adds the tile.

Metro's file watcher can miss edits on this NTFS drive: if the device shows old behaviour after a change, restart Metro with `--clear` and relaunch the app.
Debug builds crash on about 1 in 8 cold starts when Today has items (SIGSEGV in React Native's renderer, #111); relaunch. Release builds (`./gradlew assembleRelease`, JavaScript bundled) did not crash in 84 cold starts.
React Native's development warning toast sits over the tab bar and swallows taps; close it with its X.
On a fresh emulator, Chrome asks to sign in once ("Use without an account") and a Google account screen can appear; press back to leave it.
The yellow "Open debugger to view warnings" note on the emulator is React Native's debugger socket trying `10.0.2.2:8081`; it does not affect the app.

## Stop and free resources

`adb emu kill`, `(cd android && ./gradlew --stop)`, `adb kill-server`, stop Metro and the e2e server, and `docker compose -f infra/docker-compose.yml stop`.
