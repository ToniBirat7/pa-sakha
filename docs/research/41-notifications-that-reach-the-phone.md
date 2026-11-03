# 41. Notifications that reach the phone when the app is closed

Written 2026-11-03 by Claude, because [daily use](../plan/daily-use.md) lists it as missing: reminders are scheduled on the phone only when it syncs, a late answer shows at the next open, and nothing reaches a closed app.
It follows [report 20](20-client-software-2026.md) section 5.2 and [report 31](31-alert-channels-and-telegram-in-nepal.md) section 5, under [ADR 0031](../adr/0031-client-software-one-inbox.md), which the founder accepted as A-42: "push only wakes the app and carries an id".
Every external fact was read at the URL beside it on 2026-11-03; what could not be confirmed is marked "not verified".
Facts about our own code were read in the repository on the same day.

## 1. What exists today

### 1.1 The phone schedules its own notifications

`apps/mobile/src/notifications.ts` plans, from the person's settings: the morning plan daily at `morning_at`, the evening check-in (or the weekly review on `weekly_day`) at `evening_at`, and each open item's `remind_at` up to 14 days ahead.
Rituals inside quiet hours are left out; reminders the person asked for are not.
`apps/mobile/src/notifier.ts` cancels everything and schedules the plan again on each sync, on one channel, with Done and Later on a reminder.
The words are fixed in code ("Time for your morning plan."), except a reminder, whose body is the item's title.

### 1.2 Those alarms are inexact today

expo-notifications 57.0.21 (MIT) sets an exact alarm only when Android says the app may: `ExpoSchedulingDelegate.setupAlarm` calls `setExactAndAllowWhileIdle` when `canScheduleExactAlarms()` is true and `setAndAllowWhileIdle` otherwise (read in `node_modules/expo-notifications/android/.../ExpoSchedulingDelegate.kt`).
Our manifest (`apps/mobile/android/app/src/main/AndroidManifest.xml`) and `app.json` declare neither `SCHEDULE_EXACT_ALARM` nor `USE_EXACT_ALARM`, so every Sakha notification is an inexact alarm.
For an inexact alarm on Android 12 and later, "the system invokes the alarm within one hour of the supplied trigger time, unless any battery-saving restrictions are in effect such as battery saver or Doze" ([Android, schedule alarms](https://developer.android.com/develop/background-work/services/alarms/schedule)).
In Doze, `setAndAllowWhileIdle()` cannot fire "more than once per nine minutes, per app" ([Android, Doze](https://developer.android.com/training/monitoring-device-state/doze-standby)).
So a reminder for 09:00 may ring as late as about 10:00 today; how late it really rings on the founder's phone is not measured.
Expo's own docs say the same: without the permission "scheduled notifications arrive at an approximate time" ([Expo Notifications](https://docs.expo.dev/versions/latest/sdk/notifications/)).
That page also lists `getExactAlarmPermissionsAsync` and `requestExactAlarmPermissionsAsync`; the installed 57.0.21 has no function with "exact" in its JavaScript build (checked in `node_modules`), so the page describes a later SDK.

### 1.3 Firebase Messaging is already in the APK, inert

expo-notifications 57.0.21 links `com.google.firebase:firebase-messaging:25.0.1` (its `android/build.gradle`, line 43) and registers a `FirebaseMessagingService`.
With no `google-services.json` the app never registers with Firebase, so nothing is sent today (not verified on a device, read from the build files).
When a message arrives, Expo's native code builds a notification from the data keys `title` and `message` (`RemoteNotificationContent`, `NotificationData`), uses `tag` as its identifier so a newer one replaces it, and then runs any registered background task (`FirebaseMessagingDelegate.onMessageReceived`).
That means a data-only message can show a line on a closed app without starting the JavaScript runtime (read from the source, not verified on a device).

### 1.4 What the server raises

| Event | Where in code | Reaches a closed phone today |
|---|---|---|
| Morning plan | `rituals.run_ritual` from `workflows.ritual_sweep` every 5 minutes, with a 4-hour catch-up | Only the phone's own alarm at `morning_at`, whether or not a plan was made |
| Evening check-in, weekly review | The same sweep | The same |
| A reminder at its time | `rituals.deliver_reminder` posts "Reminder: ..." into the chat | Only if the phone synced after the reminder was set and within 14 days of it |
| A held reply answered late | `chat.answer_held` from `workflows.unanswered_sweep` (message kinds `held`, `chat:late`) | No: it shows at the next open |
| An approval waiting | `agent.guard.Guard`, listed by `GET /v1/approvals` | No |
| A question or a fact to confirm | `GET /v1/inbox` (ADR 0028) | No |
| Unsolicited nudges | `rituals.may_nudge` has no caller ([progress log](../plan/progress-log.md), Day 11, item 22) | Nothing sends one |

`devices` holds `platform` and `last_seen_at` and no push token (`db/models.py`).

### 1.5 The server is a laptop that is often off

The founder starts the stack on demand and stops it after (CLAUDE.md, [daily use](../plan/daily-use.md)).
While it is off no sweep runs and no push can be sent, so the phone's own alarms are the only thing that rings.
Any design must keep them: push adds what only the server knows, it does not replace the phone's schedule.

## 2. Ways to wake an Android app that is closed

### 2.1 Firebase Cloud Messaging, HTTP v1, sent directly

- Sending: `POST https://fcm.googleapis.com/v1/projects/<id>/messages:send` with an OAuth 2.0 token of scope `https://www.googleapis.com/auth/firebase.messaging` ([Firebase, v2 send API](https://firebase.google.com/docs/cloud-messaging/send/v2-api), which documents the same endpoint).
  We already lock `google-auth` 2.58.1 (Apache-2.0) and `httpx2`, which together mint that token from a service account and send, so no new Python package is needed.
- Cost: "Cloud Messaging (FCM) | No-cost" ([Firebase pricing](https://firebase.google.com/pricing)).
  The default quota is 600,000 messages a minute per project, and at most 240 messages a minute and 5,000 an hour to one Android device ([Firebase, throttling and quotas](https://firebase.google.com/docs/cloud-messaging/throttling-and-quotas)).
- Message types: "Notification messages contain a predefined set of user-visible keys"; "Data messages, by contrast, contain only your user-defined custom key-value pairs"; the "Maximum payload for both message types is 4096 bytes" ([Firebase, message types](https://firebase.google.com/docs/cloud-messaging/customize-messages/set-message-type)).
- Priority: high priority lets FCM "wake a sleeping device when necessary"; a high-priority message that shows nothing "may be deprioritized to normal priority" ([Firebase, message priority](https://firebase.google.com/docs/cloud-messaging/android/message-priority)).
  Ours always shows a line (section 1.3), so high priority is allowed.
- Lifetime: `ttl` runs from 0 to 2,419,200 seconds (28 days), the default is four weeks, and an offline device gets what is pending when it reconnects ([Firebase, message lifespan](https://firebase.google.com/docs/cloud-messaging/customize-messages/setting-message-lifespan)).
- A force-stopped app gets nothing: "FCM follows this recommendation and thus does not deliver messages to stopped apps", and an FCM engineer named OnePlus and Oppo as phones whose swipe from recents force-stops an app ([quickstart-android #368](https://github.com/firebase/quickstart-android/issues/368), [firebase-android-sdk #2917](https://github.com/firebase/firebase-android-sdk/issues/2917)).
  Whether ColorOS 13 still does this on a swipe is not verified (section 5).
- The handler has "a short execution window": handle the message within 10 seconds and use WorkManager for anything longer ([Firebase, receive messages](https://firebase.google.com/docs/cloud-messaging/android/receive-messages)).
- Nepal: the list of the September 2025 block named Facebook, Messenger, Instagram, YouTube, WhatsApp, X and other social platforms, not Firebase or Google Play services ([JURIST](https://www.jurist.org/news/2025/09/nepal-blocks-26-social-media-platforms-in-historic-crackdown/), quoted from a search result because the page refuses automated reading), and after the protests the platforms other than Telegram were reopened ([Techpana, 2025-10-12](https://techpana.com/2025/153500/ban-on-other-social-media-platforms-lifted-but-telegram-still-restricted-isps-warned-of-action-of-reopening-it), via [report 31](31-alert-channels-and-telegram-in-nepal.md)).
  Delivery on Ncell and Nepal Telecom data is not verified, and that a phone without Google Play services gets no FCM at all is from memory (not verified).

### 2.2 Expo's push service

- Cost: "There is no cost associated with sending notifications through Expo push notification service"; up to 600 notifications a second per project ([Expo, push FAQ](https://docs.expo.dev/push-notifications/faq/)).
- On Android it rides on FCM: the app still needs a Firebase project, `google-services.json` ("required for your Android app to be registered with FCM") and an FCM v1 service account key uploaded to Expo ([Expo, FCM credentials](https://docs.expo.dev/push-notifications/fcm-credentials/)).
- So it adds a second processor in front of Google: Expo "doesn't store the contents of push notifications any longer than it takes to deliver them" and keeps them "only in memory and in message queues, not in databases" ([Expo, push FAQ](https://docs.expo.dev/push-notifications/faq/)); its privacy policy says it may collect "the end-users' push tokens" and sets no retention period ([Expo privacy](https://expo.dev/privacy)).
  Push receipts "are cleared after 24 hours", the payload limit is 4,096 bytes, and an access token can be required for every send ([Expo, sending notifications](https://docs.expo.dev/push-notifications/sending-notifications/)).
- What it saves us: one HTTP call to Expo instead of one to Google.
  What it costs: an Expo account and project id, Google's key held by Expo, and one more party in the privacy notice and the Play data-safety form.
- Nepal: Expo's servers are reached over the public internet; no block was found, delivery is not verified.

### 2.3 UnifiedPush and ntfy

- UnifiedPush needs a distributor app on the phone: Sunup, ntfy, gCompat-UP (which itself uses FCM), NextPush or Conversations ([UnifiedPush, distributors](https://unifiedpush.org/users/distributors/)).
  An "embedded FCM distributor" exists as "a fallback solution when the system has no distributor installed and the Play Services are available" ([UnifiedPush, implementations](https://unifiedpush.org/developers/implementations/)).
- The server side uses "a Web Push library" ([UnifiedPush, implementations](https://unifiedpush.org/developers/implementations/)), so the sender written for the web (section 4) would also serve UnifiedPush.
- ntfy's Android app needs "instant delivery", a foreground service shown as a permanent notification, to get messages in Doze; the Play build uses Firebase for `ntfy.sh` without it, and "Without instant delivery, messages may arrive with a significant delay" ([ntfy, phone](https://docs.ntfy.sh/subscribe/phone/)).
- ntfy.sh caches messages for 12 hours by default and states only TLS, no end-to-end encryption ([ntfy privacy](https://docs.ntfy.sh/privacy/)); the server is dual Apache 2.0 and GPLv2 ([GitHub](https://github.com/binwiederhier/ntfy)).
- Cost: free hosted or self-hosted; the person installs and keeps alive a second app, which on an Oppo phone needs the same battery exemptions as Sakha (section 5).
- Fit: for a person who wants no Google at all, later; not for the founder's two weeks and not for a general user in Nepal.

### 2.4 Alarms on the device

- Exact alarms need the "Alarms & reminders" special access.
  `SCHEDULE_EXACT_ALARM` is "no longer being pre-granted to most newly installed apps targeting Android 13 and higher" on a device running Android 14 or later; it stays granted on Android 12 and 13, and an app that already had it keeps it when the device upgrades ([Android 14, exact alarms](https://developer.android.com/about/versions/14/changes/schedule-exact-alarms)).
  Our target SDK is 36 (`react-native/gradle/libs.versions.toml`), so a new install on Android 14 or later must ask.
- `USE_EXACT_ALARM` is granted on install and cannot be revoked, but Play allows it "only when your app's core, user facing functionality requires precisely-timed actions", naming alarm or timer apps and calendar apps that show event notifications; other apps "should evaluate if using `SCHEDULE_EXACT_ALARM` as an alternative is an option" ([Play, permissions policy](https://support.google.com/googleplay/android-developer/answer/16558241)).
  Sakha is neither, so `USE_EXACT_ALARM` is out.
- Asking for `SCHEDULE_EXACT_ALARM`: check `canScheduleExactAlarms()`, explain why in the app, open `ACTION_REQUEST_SCHEDULE_EXACT_ALARM`, and listen for `ACTION_SCHEDULE_EXACT_ALARM_PERMISSION_STATE_CHANGED`; when it is revoked "your app stops, and all future exact alarms are canceled" ([Android, schedule alarms](https://developer.android.com/develop/background-work/services/alarms/schedule)).
- Alarms are cancelled at shutdown and must be set again on `BOOT_COMPLETED` (same source); expo-notifications declares `RECEIVE_BOOT_COMPLETED` in its manifest.
- Cost: nothing; no third party sees anything; works with no network, in Nepal or anywhere.
  What it cannot do: tell the phone about anything the server learned after the last sync.

### 2.5 FCM's next message types (preview)

- `android_v2` adds `RemoteNotification` ("urgent, time-sensitive user-visible notification") and `BackgroundSync` ("Non-urgent data messages"); with `mutable_content` the app's `onNotificationReceived()` may change or decrypt the notification but "must return a NotificationResponse within 20 seconds", or Google Play services posts the fallback text from the message ([Firebase, v2 send API](https://firebase.google.com/docs/cloud-messaging/send/v2-api)).
- It is a pre-GA preview with an early-access SDK (`firebase-messaging:26.1.0-eap01`, same source), and expo-notifications does not use it.
- It is the right shape for us later (a fixed fallback line Google holds, the real line fetched or decrypted on the phone), and Android's Doze guide already tells apps to use `RemoteNotification` for user-facing messages ([Android, Doze](https://developer.android.com/training/monitoring-device-state/doze-standby)).

### 2.6 Side by side

| Way | Cost | Who sees what | Works on a closed app | Works with the laptop off | Nepal |
|---|---|---|---|---|---|
| FCM v1 direct | Free | Google: token, time, size, and the payload in clear | Yes, unless force-stopped | No | No block found; not verified on Ncell or Nepal Telecom |
| Expo push | Free | Expo (in memory) and then Google | The same as FCM | No | Not verified |
| UnifiedPush with ntfy | Free | The ntfy server (12 h cache), or nobody if self-hosted | Only while the distributor app survives | No | Not verified |
| Exact alarm on the phone | Free | Nobody | Yes, unless force-stopped | Yes | Works offline |
| Inexact alarm (today) | Free | Nobody | Up to an hour late | Yes | Works offline |

## 3. Privacy: what a push may hold

The rule for this project (ADR 0031): push "carries an opaque id and a generic line, never content; the client fetches the card with its own token"; quiet hours and the nudge budget are applied on the server before sending.
Read with CLAUDE.md, that means a notification's words hold nothing personal beyond what the person chose to see, and the words that matter come over our own API.

What each party sees:
- Google (FCM): it uses Firebase installation IDs to address devices and "retains Firebase installation IDs until the Firebase customer makes an API call to delete the ID", then removes them "from live and backup systems within 180 days" ([Firebase privacy](https://firebase.google.com/support/privacy)).
  That page says nothing on how long a message body is kept after delivery (not verified); before delivery it is stored for up to the message's `ttl`, at most 28 days (section 2.1).
  FCM does not encrypt a payload end to end on its own: the v2 page lists decrypting an end-to-end encrypted payload among the work the app's own handler may do ([Firebase, v2 send API](https://firebase.google.com/docs/cloud-messaging/send/v2-api)), so whatever we put in a payload in clear Google can read.
  Delivery metrics are also collected: "Aggregated Delivery Data does not require Google Analytics to function", and it covers devices with data collection enabled ([Firebase, understand delivery](https://firebase.google.com/docs/cloud-messaging/understand-delivery)); which component on the phone reports it is not stated (not verified).
- Expo, if used: the push token and, in memory until handed to Google, the payload (section 2.2).
- The browser's push service on the web: only metadata, since the payload is encrypted (section 4).
- The lock screen: each notification keeps Android's default, private, and the person can change a channel's visibility (`notifier.ts`, [report 20](20-client-software-2026.md) section 5.2).

So the payload is fixed, and the same for every kind:

```json
{"message": {"token": "<device token>", "android": {"priority": "high", "ttl": "14400s", "collapse_key": "sakha",
  "data": {"title": "Sakha", "message": "Something is waiting for you.", "tag": "<notice id>", "channelId": "sakha"}}}}
```

- One line for all kinds, so Google learns that something happened and when, never what (the morning plan, a reminder and an approval look alike).
- The notice id is a fresh UUIDv7 made for the push, never a row id of an item, message or approval: a row id would let Google link two pushes about the same thing.
- No reminder title, name, place, amount, or any word from someone else (ADR 0006, ADR 0010).
- After a tap, or in a background task once that step exists (section 7, step 6), the phone fetches `GET /v1/notices/<id>` with its own session and shows the line for that kind, written in code ("Sakha answered your message.", "Something needs your yes.", "Reminder: <the title the person wrote>").
- An approval is never given from a notification button: it opens the approval with its arguments in view (ADR 0031).
- The Play data-safety form must list the FCM token as a device identifier ([report 20](20-client-software-2026.md) section 6), and the privacy notice must name Google as a processor of push metadata (A-42 accepted this).

## 4. The web: Web Push with VAPID

- The Push API is Baseline, widely available since March 2023; an app needs an active service worker, and messages arrive "whether or not the web app is in the foreground, or even currently loaded" ([MDN, Push API](https://developer.mozilla.org/en-US/docs/Web/API/Push_API)).
- Chrome's push service is FCM: a VAPID subscription returns an endpoint on `fcm.googleapis.com`, and "You no longer need a Firebase project" ([Chrome for Developers](https://developer.chrome.com/blog/web-push-interop-wins)).
- On Android the system wakes the browser for a push "regardless of whether the app is closed or not"; on a desktop a push is missed only when the browser "is completely closed, i.e. not running at all" ([web.dev, push FAQ](https://web.dev/articles/push-notifications-faq)).
- What the push service sees: the endpoint, the time, the size and the headers (`TTL`, required; `Urgency` and `Topic`, optional), but not the content: "By encrypting the payload, a push service can't read the data that's sent"; the VAPID `sub` is a URL or `mailto` address, and 4,096 bytes is the minimum payload a push service must accept ([web.dev, push protocol](https://web.dev/articles/push-notifications-web-push-protocol)).
  The encryption is RFC 8291, which secures messages "against inspection, modification, and forgery by a push service" ([RFC 8291](https://www.rfc-editor.org/rfc/rfc8291)).
- Every push must end in a shown notification: if the handler shows none, Chrome shows "This site has been updated in the background", and fetching the text over the network inside the push event is a common way to hit that ([Pushpad](https://pushpad.xyz/blog/chrome-push-notifications-this-site-has-been-updated-in-the-background), secondary; [W3C push-api #313](https://github.com/w3c/push-api/issues/313)).
  So on the web the kind's code-written line travels in the encrypted payload, and the service worker shows it before anything else; the content still comes from our API after the click.
- iPhone: only for a web app added to the Home Screen, from iOS 16.4 ([report 31](31-alert-channels-and-telegram-in-nepal.md) section 5).
- Where we stand: the web app has no manifest or service worker, and it is surface work, paused until the brain gate (CLAUDE.md).

## 5. Oppo and other Chinese-made phones

The founder's phone is an Oppo CPH2285 on Android 13 ([report 35](35-voice-home-design.md), observed 2026-10-31); its ColorOS version is not recorded (not verified).

- [dontkillmyapp.com](https://dontkillmyapp.com/) rates Oppo 4 out of 5 for killing background apps (Huawei, Xiaomi, OnePlus and Samsung 5, Vivo and realme 3).
  Its Oppo page says "Background services are being killed" when the screen turns off, offers "No known solution on the dev end", and lists what the person must do: lock the app in recents, allow it in the startup manager, turn off battery optimisation for it, and allow background activity under App info, Battery usage ([dontkillmyapp, Oppo](https://dontkillmyapp.com/oppo)); its steps were written for ColorOS 6 and the F1S.
- Current ColorOS guides name the same switches: Auto Launch, Allow Background Activity, Associated Launch, lock in recents, and Sleep Standby Optimisation off ([Chinese Phone Guy](https://www.chinesephoneguy.com/blog/chinese-phone-notification-lag-fix), secondary).
- If ColorOS force-stops Sakha (a swipe from recents on some Oppo builds, section 2.1), both FCM and the phone's alarms stop until the person opens the app again.
  The check is read-only: `adb shell dumpsys package app.pasakha | grep stopped` after a swipe ([firebase-talk](https://groups.google.com/g/firebase-talk/c/ncjSHchyeZk)); `stopped=true` means nothing will arrive.
- What the platform lets an app do: open `ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS` for the person to choose; the direct request `ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS` is for listed cases only, and "Google Play policies prohibit apps from requesting direct exemption ... unless the core function of the app is adversely affected"; a chat app that can use FCM is "Not Acceptable" ([Android, Doze](https://developer.android.com/training/monitoring-device-state/doze-standby)).
- What apps do (mine, from the sources above): a settings card that says plainly which switches keep reminders on time, opens the app's own settings page, checks `isIgnoringBatteryOptimizations()`, and says on Today when the last reminder rang late.
  A foreground service only to stay alive is against Android's guidance ("Don't start a foreground service just to prevent the system from determining that your app is idle", [Android, Doze](https://developer.android.com/training/monitoring-device-state/doze-standby)).
- Whatever the phone drops, the server still has it: the reminder is posted in the chat and the item waits in Today, so nothing is lost, only late.

## 6. Licences, against ADR 0014

| Library | Where | Licence | Verdict |
|---|---|---|---|
| expo-notifications 57.0.21 | Phone, already shipped | MIT (its `package.json`) | Allowed |
| firebase-messaging 25.0.1 (pulled in by expo-notifications) | Phone, already linked | Apache-2.0 for the SDK source (not verified for this artifact); a vendor SDK that reports delivery data | Licence allowed, but ADR 0014 says "any vendor SDK with telemetry" needs an ADR: an addendum to ADR 0031 before `google-services.json` is added |
| expo-task-manager 58.0.13 (for step 6 only) | Phone | MIT ([npm](https://registry.npmjs.org/expo-task-manager/latest)) | Allowed; pin the release that matches Expo 57 |
| google-auth 2.58.1, httpx2 | API, already locked | Apache-2.0 ([PyPI](https://pypi.org/project/google-auth/)) | Allowed; no new package for FCM |
| firebase-admin 7.7.0 | API | Apache-2.0 ([PyPI](https://pypi.org/project/firebase-admin/)) | Allowed but not needed |
| py-vapid 1.9.6 | API, web step | MPL-2.0 ([PyPI](https://pypi.org/project/py-vapid/)), needs only `cryptography` | Allowed (file-level MPL) |
| http-ece 1.2.1 | API, web step | MIT ([PyPI](https://pypi.org/project/http-ece/)), needs only `cryptography` | Allowed |
| pywebpush 2.5.0 | API | MPL-2.0, but requires `aiohttp`, which requires `aiohappyeyeballs` 2.7.1 under PSF-2.0 ([PyPI](https://pypi.org/project/aiohappyeyeballs/)) | PSF-2.0 is not on ADR 0014's list: use py-vapid and http-ece with `httpx2` instead |
| expo-unified-push 0.6.0 (later, optional) | Phone | MIT ([npm](https://registry.npmjs.org/expo-unified-push)) | Allowed |
| UnifiedPush android-connector 3.3.5 (under it) | Phone | Apache-2.0, with Google Tink 1.23.0 (Apache-2.0) ([Maven Central](https://central.sonatype.com/artifact/org.unifiedpush.android/connector)) | Allowed |
| ntfy | The person's own distributor, not shipped by us | Apache-2.0 or GPLv2 | Not our code; nothing to decide |

The PyPI and npm licence fields were read from their JSON APIs on 2026-11-03; `tools/license-check` confirms them when a package is added.

## 7. Recommendation

1. Keep the phone's own schedule as the base, and make it exact: declare `SCHEDULE_EXACT_ALARM`, ask for it on Android 14 and later with a reason, and never `USE_EXACT_ALARM`.
   It is free, works with the laptop off and the network down, and no one else sees anything.
2. Add FCM HTTP v1, sent directly from the API, for what only the server knows: a late answer, an approval or question waiting, a reminder set on another device since the phone last synced, and later "cleared elsewhere".
   Not Expo's push service: it still needs Firebase on Android and only adds a second processor.
3. Every push is the fixed line of section 3 with a fresh notice id; the real line comes from `GET /v1/notices/<id>`.
4. Web Push with VAPID for the web app when its surface work resumes, sharing the notices and the quiet-hours rule, with the kind's code-written line in the encrypted payload.
5. UnifiedPush later, as a choice for people who want no Google, reusing the Web Push sender.
6. On the Oppo, a settings card for the ColorOS switches, and a measurement before and after.

Founder decisions this needs (a new open question, suggested Q-73): a Firebase project under the founder's Google account; an addendum to ADR 0031 for the Firebase SDK's telemetry under ADR 0014; and whether push is pulled into Phase B for the two weeks of use (B8) or waits with the other surface work.

## 8. Order of work

Each step is small, has its own tests, and none calls a model, so none needs an eval trial (ADR 0027); the gate is `tools/check.sh` with `mobile` added where the phone changes.

| Step | Server | Phone | Web | Model-free |
|---|---|---|---|---|
| 0. Measure | Nothing | The founder sets three reminders 10, 30 and 60 minutes ahead, swipes Sakha away, locks the phone, and notes when each rings; then `dumpsys package app.pasakha` for `stopped` over USB (read-only; nothing is launched on the phone) | Nothing | Yes |
| 1. Exact alarms | Nothing | `SCHEDULE_EXACT_ALARM` through a config plugin; a small native function in `apps/mobile/modules` for `canScheduleExactAlarms()` and the settings intent; a Settings line that asks with a reason; reschedule on grant. Expo then uses `setExactAndAllowWhileIdle` with no other change | Nothing | Yes |
| 2. Keep it alive on Oppo | Nothing | A Settings card: the ColorOS switches in plain words, a button to the app's settings page, `isIgnoringBatteryOptimizations()` shown; then step 0 again | Nothing | Yes |
| 3. Notices and endpoints | Migration: `notices` (id, user, kind, target, created, sent, seen, cleared) and `push_endpoints` (device, kind `fcm` or `webpush`, token sealed with the user's key as the calendar push-channel token is, so it joins `db.sealed.SEALED` with the rotator's grants), both with RLS forced, a policy and grants in the same migration (ADR 0017), indexes on foreign keys; `PUT` and `DELETE /v1/devices/push`, `GET /v1/notices`, `GET /v1/notices/{id}`, `POST /v1/notices/{id}/seen`; `pnpm generate:api` | Nothing yet | Nothing yet | Yes |
| 4. The sender | `pa_sakha_core.push`: FCM v1 with `google-auth` and `httpx2`, a service account file and project id from settings that the founder puts in `.env`, per-kind TTL, one collapse key, no retries of its own (the sweep retries, as for model calls); a DBOS step that takes a notice id only; a sweep that sends unsent notices still inside their TTL; quiet hours applied before sending, reminders excepted; tests with a fake sender, as the e2e server passes fakes; span attributes added to `ALLOWED_KEYS` with canary tests; error messages without content | Nothing yet | Nothing yet | Yes |
| 5. Raise notices | A notice where a late answer is posted (`answer_held`), where the Guard holds an approval, and where `deliver_reminder` posts a reminder whose item changed after the device's last sync, so the phone's own alarm and the push never both ring; account deletion removes both tables with the user | Nothing yet | Nothing yet | Yes |
| 6. Phone registers and opens | Nothing new | `android.googleServicesFile`; `getDevicePushTokenAsync()` after sign-in and on token change, sent to `PUT /v1/devices/push`; removed and cleared on sign-out; a tap fetches the notice and opens Chat, Today or the approval; jest tests, then one run on the founder's phone started by the founder | Nothing | Yes |
| 7. The line for each kind | `GET /v1/notices/{id}` returns the kind's code-written line | A background task (expo-task-manager) fetches it within the handler's 10 seconds and replaces the generic line under the same tag; on failure the generic line stays; a "cleared" push at normal priority dismisses a notice answered elsewhere | Nothing | Yes |
| 8. Web Push | VAPID key pair in settings; the sender gains `webpush` with py-vapid and http-ece over `httpx2` | Nothing | Manifest, service worker that shows the line from the encrypted payload in `waitUntil`, subscribe on a tap in Settings, Playwright with a fake push service | Yes |
| 9. UnifiedPush (optional) | The Web Push sender serves UnifiedPush endpoints too | expo-unified-push, offered only when a distributor is installed | Nothing | Yes |

Steps 0 to 2 touch only the phone and need no decision; steps 3 to 7 wait on Q-73 and the ADR addendum; step 8 waits for web surface work to resume.

## 9. Not verified

- How late today's inexact alarms ring on the founder's Oppo, and whether a swipe from recents force-stops Sakha on its ColorOS build (step 0 answers both).
- Whether expo-notifications 57.0.21 shows a data-only message on a closed app as its source suggests (step 6 answers it).
- FCM and Expo delivery on Ncell and Nepal Telecom mobile data.
- How long Google keeps a delivered FCM message body, and which component on the phone reports FCM delivery data.
- That `firebase-messaging` 25.0.1 itself is Apache-2.0 (the Firebase Android SDK source is; the artifact's licence was not read).
