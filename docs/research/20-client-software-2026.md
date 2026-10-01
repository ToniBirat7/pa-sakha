# 20 - Client software for an agentic assistant in late 2026: desktop, mobile, web (as of 2026-10-01)

Written: 2026-10-01.
Scope: what the desktop, mobile and web software of an agentic personal assistant should be now, what each platform lets a client honestly gather as context, and how questions, approvals and plans should be shown on all three.
The founder's words: "the Software in desktop, mobile and web and all", in the same breath as "asks questions to choose just like Claude Code does, the UI and all".
This is a delta on [05-voice-and-clients.md](05-voice-and-clients.md), [09-auth-native-clients.md](09-auth-native-clients.md) and [06-connectors-and-data.md](06-connectors-and-data.md) sections 5 and 6; voice pipelines, sign-in and connector scopes are not repeated here.
Read first: ADRs [0003](../adr/0003-first-surfaces.md), [0008](../adr/0008-client-stack.md), [0012](../adr/0012-data-sources-and-connectors.md), [0019](../adr/0019-native-auth-broker-and-mobile-redirect.md), [0025](../adr/0025-universal-capture-and-document-ingestion.md), [system design](../architecture/system-design.md), [apps/mobile/README.md](../../apps/mobile/README.md).

Convention.
Every source was checked on 2026-10-01.
A claim with a plain link was read on that page.
"(secondary)" means I read it in a search result or a secondary article and did not open the primary page.
"(not verified)" means I could not open a source, or the claim is from memory.
Sourced fact and "my design" are kept apart: sections 2 to 5 are fact with short "what it means" notes, section 7 is my design.
Plain hyphens only; one sentence per line.

## Executive summary

1. The market moved from many surfaces to one agent that follows the person across surfaces.
   OpenAI retired Pulse in June 2026 and pointed people to scheduled tasks ([ChatGPT on X](https://x.com/ChatGPT/status/2067316962225684888), secondary), shut the Atlas browser on 2026-08-09 ([Wikipedia](https://en.wikipedia.org/wiki/ChatGPT_Atlas)) and merged Codex and a built-in browser into one desktop app on 2026-07-09 ([MacRumors](https://www.macrumors.com/2026/07/09/openai-chatgpt-work/), secondary).
   Claude made a session started in Chrome continue on desktop, web and phone on 2026-08-12 ([Claude blog](https://claude.com/blog/cowork-chrome-side-panel)).
   For Sakha this confirms ADR 0003's thin shells over one API, and it makes "answer on any device, cleared on the others" a baseline, not a feature.
2. The interaction the founder asked for has a public, small, copyable shape.
   Claude Code's `AskUserQuestion` takes 1 to 4 questions, each with a header of at most 12 characters, 2 to 4 options with a label and a description, a multi-select flag, and an "Other" free-text answer ([Claude Code docs](https://code.claude.com/docs/en/agent-sdk/user-input)).
   Sakha has the approval half (`ActionCard`) and, in the working tree today, the question half (`ask_user`, section 1); what is missing is one inbox that holds both on every client, and a way for it to reach a closed app.
3. Keep our own typed card schema, generated from OpenAPI; do not adopt a generative-UI framework.
   AG-UI is MIT and the most useful reference for event names ([GitHub](https://github.com/ag-ui-protocol/ag-ui)); A2UI is Apache 2.0 but still "early stage public preview" at v0.9.1 ([GitHub](https://github.com/google/A2UI)); MCP Apps renders server HTML in a sandboxed iframe ([MCP docs](https://modelcontextprotocol.io/extensions/apps/overview)), which fits neither React Native nor our rule that approvals show canonical arguments.
   Pydantic AI, which we already use, ships AG-UI and Vercel AI adapters and warns that client-supplied approvals are "not an authorization boundary" ([Pydantic AI docs](https://pydantic.dev/docs/ai/integrations/ui/overview/)), which is exactly why our `Guard` keeps approvals server-side.
4. Push is the largest missing piece of plumbing.
   Today the phone schedules its own notifications and the `devices` table holds no push token, so a question raised by the server cannot reach a closed app and cannot be cleared elsewhere once answered.
   FCM high priority must end in a visible notification or it is deprioritised ([Firebase](https://firebase.google.com/docs/cloud-messaging/android/message-priority)), Tauri's notification plugin has no action buttons on desktop ([Tauri](https://v2.tauri.app/plugin/notification/)), and web notification actions are not Baseline ([MDN](https://developer.mozilla.org/en-US/docs/Web/API/Notification/actions)); so the design is "notification wakes you, the card answers", not "answer inside the notification", except for inline reply on Android.
5. Windows signing has an answer that needs no foreign entity: the Microsoft Store.
   Microsoft re-signs MSIX packages for free with no SmartScreen warning, worldwide ([Microsoft Learn, 2026-08-29](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options)), and individual Store registration is free in "nearly 200 markets" with an ID and a selfie ([Microsoft Learn](https://learn.microsoft.com/en-us/windows/apps/publish/whats-new-individual-developer)); whether Nepal is among them is not verified.
   Tauri has no MSIX bundler ([Tauri](https://v2.tauri.app/distribute/microsoft-store/)), so the package is built with a community tool or `makeappx`, and the in-app updater is turned off in that build.
6. On-device models are not for our users yet.
   Gemini Nano through ML Kit runs on flagship phones, the Prompt API is validated for English and Korean (secondary), and ML Kit's speech recognition lists Hindi but not Nepali ([ML Kit](https://developers.google.com/ml-kit/genai/speech-recognition/android)).
   Nothing in the client should depend on an on-device LLM.
7. AppFunctions, Android's on-device tool surface for agents, is still experimental (Jetpack 1.0.0-alpha12 on 2026-09-23) and its Gemini integration is a private preview ([Android](https://developer.android.com/ai/appfunctions), [releases](https://developer.android.com/jetpack/androidx/releases/appfunctions)).
   Watch it; expose "capture to Sakha" when it reaches beta; do not build on App Actions, whose documentation still targets the Google Assistant that Gemini replaced on phones in September 2026 ([App Actions](https://developer.android.com/guide/app-actions/overview); replacement date secondary).
8. Ambient capture keeps ending in shutdowns and lawsuits.
   Rewind and the Limitless pendant ended with the Meta acquisition in December 2025 ([TechInformed](https://techinformed.com/meta-acquires-limitless-pendant-users-moved-to-free-unlimited-plan/), secondary), Dot shut on 2025-10-05 ([TechCrunch](https://techcrunch.com/2025/09/05/personalized-ai-companion-app-dot-is-shutting-down/), secondary), and Granola was sued on 2026-07-30 over bot-free recording without the other participants' knowledge ([ppc.land](https://ppc.land/granola-sued-for-recording-meetings-without-consent-to-train-ai-models/), secondary).
   Every context source in this report is therefore on-demand and user-initiated, in line with ADR 0012.
9. The web app, made installable, is the interim iPhone client.
   Apple is the largest single phone vendor in Nepal's web traffic at 25.0% ([StatCounter, September 2026](https://gs.statcounter.com/vendor-market-share/mobile/nepal)), and web push works on iOS only for a site added to the Home Screen (secondary: [MobiLoud](https://www.mobiloud.com/blog/progressive-web-apps-ios/)).
   Our web app has no manifest and no service worker today.
10. Ranked build list (detail in section 7.6): the question card on all three clients behind one inbox; streamed turns with typed events; idempotent capture with an offline queue; push with clear-on-answer; the web app as an installable PWA; store gates (report a reply, delete account in the Android app); file and image share on Android; Windows through the Store; a Wayland-proof way to summon the pill.

## 1. Where the three clients stand (repo, 2026-10-01)

This is what the recommendations start from; it is read from the code, not from the web.

| Surface | Built | Not built |
|---|---|---|
| Web (`apps/web`, React 19.3, Vite 8) | Sign-in, 18+ gate, onboarding interview with choice questions, Today (capture, rituals, items, uploads), chat with approval cards, What Sakha knows, connections (Google Calendar), settings, debug sharing; Playwright e2e | Manifest, service worker, push, share target, goals page, a questions and approvals inbox, streaming |
| Android (`apps/mobile`, Expo 57, React Native 0.86) | Sign-in, onboarding, Today, chat, What Sakha knows, document picker upload, local scheduled notifications with Done and Later buttons, text share target, quick settings tile | Server push, offline queue, share of images and files (the intent filter is `text/plain` only), widget (parked), assistant role, voice, account deletion inside the app |
| Desktop (`apps/desktop`, Tauri 2.12) | Floating pill, global shortcut that can be changed, tray, start at login, file drop, sign-in through loopback, token kept in Rust and the OS keychain, NSIS bundle | Updater, code signing, answering a question in the pill, notifications, a fallback when Wayland refuses the shortcut beyond the tray |
| Shared | `packages/ts-core` (OpenAPI types), `packages/ui` (tokens, contrast test, web components) | One card schema used by all three; React Native versions of the shared components |

Facts that shape later sections.
`POST /v1/chat` returns one whole `TurnOut` (reply, approvals, citations); nothing is streamed.
`ActionCard` (id, tool, args, names, provenance, tainted, reason, expires_at) is the approval object; `QuestionOut` (id, kind, prompt, choices) exists only for onboarding.
`DumpIn` carries no client-generated id, so a retried capture is a second capture.
`devices` has `platform` and `last_seen_at` and no push token.

In progress while this was written (uncommitted working tree, 2026-10-01): an `ask_user` tool with a `questions` table, `GET /v1/questions` and `POST /v1/questions/answers`.
Its card has a header of up to 24 characters, one question, 2 to 4 options as plain strings, a `multi` flag, a `tainted` flag and an expiry of three days; an answer is claimed once whichever device sends it, at most three wait at a time, and "something else" and skip are built in.
That is most of section 7.1; the table above and the build list describe the last commit, and section 7.1 lists only what would be added to it.

## 2. What the leading assistants ship as client software

### 2.1 Product by product

| Product | Surfaces in 2026 | Context the client itself captures | How it asks or confirms | How proactive items arrive |
|---|---|---|---|---|
| ChatGPT | Web, iOS, Android, one desktop app for Mac and Windows with ChatGPT Work, Codex and a built-in browser (2026-07-09; [MacRumors](https://www.macrumors.com/2026/07/09/openai-chatgpt-work/), [Neowin](https://www.neowin.net/news/openai-launches-chatgpt-work-and-unveils-unified-desktop-app-with-codex-built-in/), secondary); a browser extension took over from Atlas, which stopped on 2026-08-09 ([Wikipedia](https://en.wikipedia.org/wiki/ChatGPT_Atlas)) | Local files and apps with permission; computer use needs Screen Recording and Accessibility on macOS and drives the visible desktop on Windows ([ChatGPT docs](https://learn.chatgpt.com/docs/computer-use)); record mode captures meeting audio on macOS ([MacRumors, 2025-07-17](https://www.macrumors.com/2025/07/17/chatgpt-plus-gets-record-mode-macos/), secondary) | Asks before using each app, with "Always allow" per app ([ChatGPT docs](https://learn.chatgpt.com/docs/computer-use)); work started on Windows can be steered and its prompts answered from the phone (secondary) | Scheduled tasks with push on the phone; Pulse was retired in June 2026 ([ChatGPT on X](https://x.com/ChatGPT/status/2067316962225684888), secondary; the [help page](https://help.openai.com/en/articles/10291617-scheduled-tasks-in-chatgpt) returned 403, not verified) |
| Claude | Web, iOS, Android, desktop for Mac and Windows, Cowork (January 2026; [Wikipedia](https://en.wikipedia.org/wiki/Claude_(language_model)), secondary), Claude in Chrome | Folders the person picks; the Chrome extension sees and acts on the page with the person's logins ([Claude blog](https://claude.com/blog/cowork-chrome-side-panel)); quick entry on Mac takes a dragged screenshot or a clicked window and needs Screen Recording and Accessibility, Mac only ([Claude help](https://support.claude.com/en/articles/12626668-use-quick-entry-with-claude-desktop-on-mac)) | Multiple-choice questions through `AskUserQuestion` and allow, deny or edit on each tool call ([Claude Code docs](https://code.claude.com/docs/en/agent-sdk/user-input)); in Chrome, an auto-approve mode still runs "a separate check" before submitting forms, messaging or downloading, and purchases always ask ([Claude blog](https://claude.com/blog/cowork-chrome-side-panel)) | Dispatch: a desktop task reports into the same thread on the phone with a push ([XDA](https://www.xda-developers.com/claudes-dispatch-feature-turned-my-phone-into-a-remote-control-for-my-entire-workflow/), secondary); voice on Opus and Sonnet with email and calendar since 2026-07-23 ([9to5Mac](https://9to5mac.com/2026/07/23/anthropic-upgrades-claude-voice-mode-with-more-powerful-models/), secondary) |
| Gemini | The Android assistant role (Google Assistant was replaced on phones in September 2026; [Aroged](https://www.aroged.com/2026/09/29/gemini-has-completely-replaced-google-assistant-on-android/), secondary), iOS, web, Gemini in Chrome with auto browse on Android ([Google blog](https://blog.google/products-and-platforms/products/chrome/bringing-chrome-ai-to-android/), secondary) | Screen and camera in Gemini Live on Android 10 and later with 2 GB of memory ([Android](https://www.android.com/articles/gemini-on-android/), secondary); Personal Intelligence reads Gmail, Photos, YouTube, Search and Maps, worldwide except the EEA, Switzerland and the UK since 2026-04-14 ([9to5Google](https://9to5google.com/2026/04/14/gemini-personal-intelligence-global/), [TechCrunch](https://techcrunch.com/2026/04/14/google-brings-its-gemini-personal-intelligence-feature-to-india/), secondary; Nepal not verified) | Opt-in, and each connected app can be switched off (secondary); device controls from the lock screen through "Device assistance" ([Gemini help](https://support.google.com/gemini/answer/15235441), secondary) | Not verified: the release notes page ([gemini.google.com/updates](https://gemini.google.com/updates)) failed to load |
| Microsoft Copilot | Windows app, "Hey Copilot" wake word (off by default), Copilot Vision, Copilot Actions, Recall on Copilot+ PCs ([Windows blog, 2025-10-16](https://blogs.windows.com/windowsexperience/2025/10/16/making-every-windows-11-pc-an-ai-pc/), secondary) | Vision sees an app or the whole desktop only when the person shares it ([Microsoft support](https://support.microsoft.com/en-us/microsoft-copilot/using-copilot-vision-with-microsoft-copilot), secondary); Recall takes snapshots continuously once opted in ([Microsoft support](https://support.microsoft.com/en-us/windows/privacy-and-control-over-your-recall-experience-d404f672-7647-41e5-886c-a3c59680af15)) | Actions run in an "Agent Workspace" separate from the person's session ([Windows Insider blog, 2025-11-17](https://blogs.windows.com/windows-insider/2025/11/17/copilot-on-windows-copilot-actions-begins-rolling-out-to-windows-insiders/), secondary) | Not researched |
| Apple Intelligence | Siri AI in iOS 27, beta in English from 2026-09-14, not in the EU or China ([Apple](https://www.apple.com/newsroom/2026/09/siri-ai-a-profoundly-more-capable-and-personal-assistant-is-here/)) | Personal context from messages, mail and photos, and on-screen awareness ([Apple](https://www.apple.com/newsroom/2026/09/siri-ai-a-profoundly-more-capable-and-personal-assistant-is-here/)) | Third-party apps take part only through App Intents ([Apple, June 2026](https://www.apple.com/newsroom/2026/06/apple-aids-app-development-with-new-intelligence-frameworks-and-advanced-tools/)) | System surfaces only |
| Perplexity | Comet browser, free on Windows, macOS, Android and iOS ([Perplexity](https://www.perplexity.ai/hub/blog/comet-is-now-available-to-everyone-worldwide), [Wikipedia](https://en.wikipedia.org/wiki/Comet_(browser)), secondary); a system assistant on the Galaxy S26 with a wake word and the side button ([Samsung](https://www.samsung.com/levant/support/mobile-devices/how-to-use-perplexity-on-the-samsung-galaxy-s26-series/), secondary) | The page in the browser; on the S26, Samsung Notes, Calendar, Gallery, Clock and Reminder (secondary) | Not verified | Background assistants on the paid tier (secondary) |
| Raycast AI | Mac, Windows, iOS; AI chat with MCP servers and "Screen Awareness" from the focused window ([Raycast changelog](https://www.raycast.com/changelog/windows), secondary) | The focused app or window, on request | Not verified | None; it is summoned |
| Granola | Mac, Windows, iOS; meeting audio captured on the device with no bot in the call (secondary) | System and microphone audio | Consent messaging is optional and left to the user; class action filed 2026-07-30 ([ppc.land](https://ppc.land/granola-sued-for-recording-meetings-without-consent-to-train-ai-models/), secondary) | Notes after a meeting |
| Limitless, Rewind | Gone: acquired by Meta on 2025-12-05, Rewind shut on 2025-12-19 ([TechInformed](https://techinformed.com/meta-acquires-limitless-pendant-users-moved-to-free-unlimited-plan/), secondary) | Was: continuous screen and audio | - | - |
| Poke (Interaction) | No app: iMessage, SMS, Telegram, email; the first AI agent approved for Apple's Messages business chat ([9to5Mac, 2026-06-04](https://9to5mac.com/2026/06/04/apples-messages-app-on-iphone-now-has-a-third-party-ai-agent/), secondary); acquired by Cognition on 2026-07-23 ([Crypto Briefing](https://cryptobriefing.com/cognition-acquires-poke-ai-assistant/), secondary) | Connected mail and calendar only | A text reply | Texts first |
| Dot | Gone: shut on 2025-10-05 ([TechCrunch](https://techcrunch.com/2025/09/05/personalized-ai-companion-app-dot-is-shutting-down/), secondary) | - | - | - |
| Martin | Text, call, WhatsApp, Slack ([directory listing](https://tooldirectory.ai/tools/martin), secondary) | Connected inbox and calendar | A text reply | Texts first |
| Sunsama, Motion, Reclaim, Amie | Sunsama: a guided daily planning and shutdown ritual, phone secondary to desktop ([Sunsama](https://www.sunsama.com/features/daily-planning-and-shutdown), secondary); Motion repositioned to "AI employees" ([review](https://efficient.app/apps/motion), secondary); Reclaim belongs to Dropbox ([Reclaim](https://updates.reclaim.ai/announcements/reclaim-is-now-a-part-of-dropbox), secondary); Amie now leads with bot-free meeting notes ([Amie changelog](https://amie.so/changelog), secondary) | Calendar and task tools through OAuth | Step-by-step ritual screens | A ritual at a set time |

### 2.2 Patterns worth copying, and ones to avoid

- One thread of work, many surfaces: start anywhere, be asked anywhere, answer anywhere (Claude Cowork across Chrome, desktop, web and phone; ChatGPT prompts answered from the phone).
- Context on demand: a dragged screenshot, a clicked window, a shared app, a shared page.
  The products that captured continuously (Rewind, Limitless, Recall at launch, Granola) are the ones that shut, were pulled, or were sued.
- Questions as choices: a short header, 2 to 4 labelled options with one line each, an "Other" box.
- Two tiers of consent: run reversible steps without stopping, check again before anything that leaves the device, always ask for purchases ([Claude blog](https://claude.com/blog/cowork-chrome-side-panel)).
  This is ADR 0010's tiering, arrived at independently.
- Proactive items as scheduled work with a push, not as a separate feed: Pulse did not survive as its own surface.
- Messaging-first reaches people without an install, which is our Telegram pilot (ADR 0012).
- A ritual that walks the person through steps (Sunsama) is the closest thing to our morning plan and evening check-in.
- To avoid: a general "agent that clicks for you" on the phone; Play forbids it through Accessibility (section 3.1) and Gemini owns the system path.

## 3. What each platform lets a client gather, and at what policy cost

### 3.1 Android

Fleet facts for Nepal.
Android versions in September 2026: 16 at 33.4%, 15 at 18.5%, 13 at 13.6%, 14 at 11.4%, 12 at 9.4%, 11 at 7.2% ([StatCounter](https://gs.statcounter.com/android-version-market-share/mobile-tablet/nepal)).
Vendors: Apple 25.0%, Samsung 21.7%, Xiaomi 21.2%, Vivo 6.9%, Oppo 5.6%, Realme 4.8% ([StatCounter](https://gs.statcounter.com/vendor-market-share/mobile/nepal)).
StatCounter counts page views, so heavy browsers are over-represented.
New apps and updates on Play must target API 36 since 2026-08-31 ([Play](https://support.google.com/googleplay/android-developer/answer/11926878)).
Android 17 (API 37) has been public since 2026-06-16 ([Wikipedia](https://en.wikipedia.org/wiki/Android_17), secondary).

| Capability | What it gives | Consent and policy cost | Source |
|---|---|---|---|
| Share target (`ACTION_SEND`) | Whatever the person shares: text, links, images, files | None beyond the manifest; ours accepts `text/plain` only today | Repo |
| Quick settings tile | One tap to the capture box | None | Repo |
| Widget (Glance) | Capture and today's three on the home screen | None; Glance is stable at 1.2.0 ([Glance](https://developer.android.com/jetpack/androidx/releases/glance), secondary); on Android 17 a widget whose RemoteViews pass the memory limit crashes the app ([Android 17](https://developer.android.com/about/versions/17/behavior-changes-17)) | - |
| Assistant role (`VoiceInteractionService`) | Long-press power or the corner swipe opens Sakha; with the person's two system toggles, the session receives the current screen as text (`AssistStructure`) and a screenshot ([Android](https://developer.android.com/training/articles/assistant), secondary) | The person picks Sakha under Default apps; no Play declaration found (not verified); ChatGPT and Perplexity ship this ([How-To Geek](https://www.howtogeek.com/set-chatgpt-default-voice-assistant-on-android/), secondary); no wake word for third parties (report 05) | - |
| AppFunctions | An app exposes functions that an agent can discover and run on the device, "the mobile equivalent of tools within the Model Context Protocol" | Experimental preview, Android 16 and later, callers need `EXECUTE_APP_FUNCTIONS`, Gemini integration in private preview "as of May 2026"; Jetpack 1.0.0-alpha12 (2026-09-23) removed and renamed public classes, so the API is still moving | [Android](https://developer.android.com/ai/appfunctions), [releases](https://developer.android.com/jetpack/androidx/releases/appfunctions) |
| App Actions (built-in intents) | Voice shortcuts into an app from Google Assistant | The page still describes Google Assistant and carries no deprecation notice (last updated 2026-07-16), while the Assistant itself is gone from phones; treat as a dead end | [Android](https://developer.android.com/guide/app-actions/overview) |
| `NotificationListenerService` | The text of every notification from every app | A special access the person grants in Settings; Play's User Data policy asks for an in-app prominent disclosure and affirmative consent for sensitive data the person would not expect ([Play](https://support.google.com/googleplay/android-developer/answer/10144311)); I found no separate declaration form (not verified); the content is other people's words | - |
| `UsageStatsManager` (`PACKAGE_USAGE_STATS`) | Per-app foreground time, no content (report 05) | A special access granted in Settings; same prominent disclosure rule; "inventory of other apps on the device" is named as sensitive data ([Play](https://support.google.com/googleplay/android-developer/answer/10144311)) | - |
| Health Connect | Steps, sleep, heart rate and more | Part of the system from Android 14; a permission per data type, a rationale activity that shows the privacy policy, a Play declaration per data type, 30 days of history unless a further permission is granted ([Android](https://developer.android.com/health-and-fitness/health-connect/get-started)); allowed uses include fitness, wellness and coaching, never ads or data brokers ([Play](https://support.google.com/googleplay/android-developer/answer/9888170)); Google Fit APIs end with 2026 | - |
| Calendar provider | Every calendar synced to the phone, from any account type (Google, Exchange), with events, attendees and reminders | One runtime permission, `READ_CALENDAR`; no OAuth verification and no 100-user cap, because nothing goes through Google's API ([Android](https://developer.android.com/identity/providers/calendar-provider)); uploading it makes it "collected" data on the Data safety form | - |
| Contacts provider | Names and numbers on the phone | `READ_CONTACTS` runtime permission (from memory, not verified); contacts are named as sensitive data ([Play](https://support.google.com/googleplay/android-developer/answer/10144311)) | - |
| Microphone foreground service | Capture that continues when the app leaves the screen | Type `microphone` with `FOREGROUND_SERVICE_MICROPHONE` and `RECORD_AUDIO`; cannot start from the background or at boot ([Android](https://developer.android.com/develop/background-work/services/fgs/service-types)); Android 17 also requires a foreground service for any background audio, playback included, and blocks it silently otherwise ([Android 17](https://developer.android.com/about/versions/17/behavior-changes-17)) | - |
| Accessibility API | Screen content and input for every app | Forbidden for us (ADR 0012); Play: "Any use of the Accessibility API that enables an app to autonomously initiate, plan, and execute actions or decisions is strictly prohibited", and a voice assistant does not count as an accessibility tool ([Play](https://support.google.com/googleplay/android-developer/answer/10964491)) | - |
| SMS and call log | Message and call history | Forbidden for us (ADR 0012); Play allows it only for the default SMS, Phone or Assistant handler ([Play](https://support.google.com/googleplay/android-developer/answer/9888170)); note that holding the assistant role would make us eligible, which is a reason to state the ban in our own policy | - |
| Exact alarms | A reminder at the minute | `USE_EXACT_ALARM` is for alarm and calendar apps only ([Play](https://support.google.com/googleplay/android-developer/answer/9888170)); `SCHEDULE_EXACT_ALARM` is granted by the person and is off by default on new installs from Android 14; an inexact alarm may fire up to an hour late and waits in Doze ([Android](https://developer.android.com/develop/background-work/services/alarms/schedule)) | - |
| Live Updates (Android 16) | A promoted, ongoing notification chip | Only for user-started ongoing activity such as navigation or a call; "alerts", "upcoming calendar events" and "quick access to app features" are listed as wrong uses ([Android](https://developer.android.com/develop/ui/views/notifications/live-update)) | - |
| On-device models (Gemini Nano through ML Kit and AICore) | Summarise, proofread, rewrite, describe an image, a prompt API, speech recognition | Summarisation, proofreading, rewriting, image description and Prompt are Beta, speech recognition is Alpha ([ML Kit](https://developers.google.com/ml-kit/genai)); devices are flagships such as Pixel 8 to 10 and Galaxy S24 and S25 (secondary); the Prompt API was validated for English and Korean at its 2025 alpha (secondary); speech recognition basic mode runs on API 31 and later and lists `hi-IN` in beta, advanced mode is Pixel 10 and 11 only, Nepali is in neither list ([ML Kit](https://developers.google.com/ml-kit/genai/speech-recognition/android)); Gemini Nano 4 is in preview for flagships later in 2026 ([Android blog, May 2026](https://android-developers.googleblog.com/2026/05/android-ai-intelligence-system.html)) | - |

Store rules that apply to Sakha whatever it gathers.

- AI-generated content: "Apps that generate content using AI must contain in-app user reporting or flagging features that allow users to report or flag offensive content to developers without needing to exit the app" ([Play](https://support.google.com/googleplay/android-developer/answer/13985936)).
  Neither chat screen has a report action today.
- Data safety: every type that leaves the device is declared, including what SDKs collect; transfers to a service provider are not "sharing"; data processed only in memory for one request is exempt from display, but "building user profiles" is not ([Play](https://support.google.com/googleplay/android-developer/answer/10787469)).
  Sakha builds a profile by design, so the form lists messages, files, calendar, audio and identifiers as collected, encrypted in transit, with deletion on request.
- Account deletion: an app with accounts must offer deletion in the app and through a web link, and deactivation does not count ([Play](https://support.google.com/googleplay/android-developer/answer/10144311)).
  The web app has it; the Android app does not.
- Developer verification: since 2026-09-30 apps must be registered to a verified developer to install on certified devices in Brazil, Indonesia, Singapore and Thailand, through Play and six other stores, worldwide from 2027; a limited distribution account covers up to 20 devices with no ID and no fee ([Android blog, June 2026](https://android-developers.googleblog.com/2026/06/android-developer-verification.html)).
  A sideloaded pilot APK in Nepal is unaffected in 2026 and affected in 2027.

What it means.
The honest Android context set for v1 is: what the person shares, types or says; the calendar on the phone; the time zone; and, when the person invokes the assistant on a screen, that one screen.
Notification text, app usage and health data are possible, each with a disclosure screen and a Play review risk, and each is someone else's words or a sensitive category; none is needed for the life loop.

### 3.2 iOS (later for us; what changes)

- There is no path to other apps' content: no notification listener, no usage stats that leave the device, no assistant role outside Japan (report 05 sections 3.2 and 4.1).
- Siri AI reaches third-party apps only through App Intents, with personal context, app actions and on-screen awareness for apps that adopt them ([Apple, June 2026](https://www.apple.com/newsroom/2026/06/apple-aids-app-development-with-new-intelligence-frameworks-and-advanced-tools/)).
  An iOS Sakha would expose "capture", "what is my plan today" and "answer Sakha's question" as intents; the same three we would expose as AppFunctions.
- The Foundation Models framework now lets an app use "models of their choice, like Claude and Gemini, or those from any other provider that implements the new language model protocol" ([Apple, June 2026](https://www.apple.com/newsroom/2026/06/apple-aids-app-development-with-new-intelligence-frameworks-and-advanced-tools/)).
  That is about models inside an app; whether a small app can be chosen as the brain behind Siri is still not verified.
- A Live Activity lasts 8 hours, stays 4 more on the Lock Screen, carries at most 4 KB and has no network access; it can be started by a push ([Apple](https://developer.apple.com/documentation/activitykit/displaying-live-data-with-live-activities)).
  It suits a running focus session, not a reminder.
- Share extension, Action Button, Control Center and Lock Screen controls are the capture entry points (report 05); a share extension's memory ceiling is low (from memory, not verified), so it should hand the file to the app rather than upload itself.
- Until then the web app is the iPhone client: web push needs the site on the Home Screen (secondary: [MobiLoud](https://www.mobiloud.com/blog/progressive-web-apps-ios/)), iOS 26 opens every Home Screen site as a web app (secondary: [Michael Tsai](https://mjtsai.com/blog/2025/10/03/web-apps-in-ios-26/)), and Declarative Web Push from iOS 18.4 shows a notification without a service worker ([WebKit](https://webkit.org/blog/16535/meet-declarative-web-push/)).

### 3.3 Windows, macOS, Linux

| Capability | Windows | macOS | Linux | Notes and sources |
|---|---|---|---|---|
| Global hotkey | Works | Works | X11 works; on Wayland only through the XDG GlobalShortcuts portal (GNOME 48 and later, KDE Plasma 6, Hyprland with a portal), which Tauri's plugin does not use yet ([issue](https://github.com/tauri-apps/global-hotkey/issues/28), secondary); the plugin's own page says nothing about Wayland ([Tauri](https://v2.tauri.app/plugin/global-shortcut/)) | The pill already falls back to the tray |
| Tray, start at login | Built | Same code | Built; tray support varies by desktop (not verified) | Repo |
| Always on top, no focus steal | Built | Needs a non-activating panel shim (report 05) | Compositor decides on Wayland; a window rule can pin it (not verified for Tauri) | Report 05 section 5.2 |
| Active window title, app usage | No permission needed | Accessibility or Screen Recording permission | Not available on Wayland by design | Report 05 section 5.3, report 06 section 6; opt-in, P1 |
| Screenshot or window share on demand | Possible | Screen Recording permission; Claude's quick entry is the model: drag a region or click a window ([Claude help](https://support.claude.com/en/articles/12626668-use-quick-entry-with-claude-desktop-on-mac)) | Through the desktop portal (not verified) | A screenshot is untrusted content under ADR 0025 |
| Clipboard | Plugin 2.3.3 ([Tauri releases](https://v2.tauri.app/release/)) | Same | Same | Read only on an explicit paste or "capture clipboard"; never poll |
| File drop | Built | Same code | Same code | Repo |
| Notifications | "Only works for installed apps"; no action buttons on desktop ("The Actions API is only available on mobile platforms") | No actions through the plugin | No actions through the plugin | [Tauri](https://v2.tauri.app/plugin/notification/) |
| Browser extension pairing | Native messaging: host manifest found through a registry key | Manifest in a fixed folder | Manifest in a fixed folder | `allowed_origins` cannot hold wildcards; 1 MB per message from the host, 64 MiB to the host ([Chrome](https://developer.chrome.com/docs/extensions/develop/concepts/native-messaging)) |
| Auto-update | Tauri updater 2.12.0; "Tauri's updater needs a signature to verify that the update is from a trusted source. This cannot be disabled"; losing the private key ends updates for installed users ([Tauri](https://v2.tauri.app/plugin/updater/)) | Same | AppImage | The updater's key is separate from OS code signing |
| Code signing | See below | Developer ID and notarisation (report 05) | None needed | - |

Windows signing for a founder in Nepal, in order of cost.

| Route | Cost | Open to Nepal | SmartScreen | Source |
|---|---|---|---|---|
| Microsoft Store, MSIX | Free; Microsoft re-signs | "Worldwide"; individual registration free in "nearly 200 markets" with a government ID and a selfie (Nepal not verified) | No warning | [code signing options](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options), [registration](https://learn.microsoft.com/en-us/windows/apps/publish/whats-new-individual-developer) |
| Microsoft Store, EXE or MSI link | A certificate from a Trusted Root CA | Yes | No prompt during Store install | Same page; this is the only Store route Tauri documents: "Currently Tauri only generates EXE and MSI installers" ([Tauri](https://v2.tauri.app/distribute/microsoft-store/)) |
| OV certificate from a CA | USD 150 to 300 a year; the key must live on a hardware token or cloud HSM since June 2023 | Yes | Warnings until reputation builds | [code signing options](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options) |
| EV certificate | USD 400 and up | Yes | "Same as OV since 2024", no instant pass | Same |
| Azure Artifact Signing | About USD 9.99 a month | No: organisations in the US, Canada, EU, UK, Australia, New Zealand, Japan, South Korea, Singapore, Switzerland, Norway and Israel; individuals in the US or Canada | Reputation builds | [quickstart, updated 2026-09-29](https://learn.microsoft.com/en-us/azure/artifact-signing/quickstart) |

Tauri has no MSIX bundler, so the Store package is built outside it: a community bundler exists ([tauri-windows-bundle](https://github.com/Choochmeque/tauri-windows-bundle), secondary) and other projects run `makeappx` on the output of `tauri build --no-bundle` (secondary).
Inside an MSIX the Store delivers updates, so the Tauri updater must be compiled out of that build (secondary).
How start at login, the loopback sign-in listener, the keychain and the global shortcut behave inside an MSIX container is not verified and needs a Windows machine.

Screen memory products, since the brief asks what they triggered.
Recall in 2026 is opt-in, needs Windows Hello, keeps snapshots on the device, skips private browsing and DRM content, lets the person exclude apps and sites, and filters sensitive data by default ([Microsoft support](https://support.microsoft.com/en-us/windows/privacy-and-control-over-your-recall-experience-d404f672-7647-41e5-886c-a3c59680af15)).
Independent tests still found card numbers captured with the filter on ([Tom's Hardware](https://www.tomshardware.com/software/windows/microsoft-recall-screenshots-credit-cards-and-social-security-numbers-even-with-the-sensitive-information-filter-enabled), secondary).
The earlier history is in report 06 section 6; the lesson stands: capture a screen only when the person asks.

Tauri itself.
The current release is 2.12.0 of 2026-09-26, and the release page lists no 3.x version ([Tauri releases](https://v2.tauri.app/release/)); the 3.0 milestone on GitHub was a quarter done on 2026-09-21 ([milestone](https://github.com/tauri-apps/tauri/milestone/5), secondary).
ADR 0008's note that "a Tauri 3 alpha started 2026-09-13" could not be confirmed.

### 3.4 Web

| Capability | State in 2026 | Source | For Sakha |
|---|---|---|---|
| Install as an app | Chromium offers install from a manifest; on iOS 26 any Home Screen site opens as a web app | [Michael Tsai](https://mjtsai.com/blog/2025/10/03/web-apps-in-ios-26/) (secondary) | Add a manifest and icons; cheap |
| Web Push | Chromium, Firefox, Safari; on iOS only for a Home Screen web app; Declarative Web Push from iOS 18.4 needs no service worker | [WebKit](https://webkit.org/blog/16535/meet-declarative-web-push/); iOS rule secondary | Reaches desktop browsers and iPhones before native apps exist |
| Notification action buttons | "Limited availability", not Baseline; only on service worker notifications; no inline reply | [MDN](https://developer.mozilla.org/en-US/docs/Web/API/Notification/actions) | A web notification opens the card; it does not answer it |
| Share target | "Limited availability" and experimental; installed PWA only | [MDN](https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Manifest/Reference/share_target) | Works on Android Chrome; the native app already covers that; skip |
| File System Access | "Limited availability" | [MDN](https://developer.mozilla.org/en-US/docs/Web/API/Window/showOpenFilePicker) | Not needed; a file input and drag and drop already work |
| Background Sync | Chrome and Edge only; not Safari, not Firefox | [MDN](https://developer.mozilla.org/en-US/docs/Web/API/Background_Synchronization_API) | The offline queue must also flush when the app is next opened |
| WebAuthn, passkeys | Belongs to the hosted AuthKit page, not our app (report 09); AuthKit passkey support not verified | - | Nothing to build |
| Speech | `SpeechRecognition` sends audio to a recognition service by default; `processLocally` keeps it on the device after a language pack download | [MDN](https://developer.mozilla.org/en-US/docs/Web/API/Web_Speech_API/Using_the_Web_Speech_API) | By default the audio goes to the browser vendor, outside our ZDR routing; use our own speech route (ADR 0007, 0025); Nepali language packs not verified |
| Chrome extension (MV3) | From 2026-08-01, user data "must now be strictly necessary to the extension's disclosed single purpose", all collection is disclosed, and later changes are announced to users; browsing activity only for a user-facing feature shown prominently; no human reading without consent | [Chrome blog](https://developer.chrome.com/blog/cws-policy-updates-2026), [Limited Use](https://developer.chrome.com/docs/webstore/program-policies/limited-use) | Report 06 section 5.1 stands; the single purpose is "send the page I am on, or my history, to my Sakha" |

## 4. How agent UI is rendered across clients

### 4.1 The options

| Option | What it is | Licence | Maturity | Python backend | React web, React Native, tiny Tauri window |
|---|---|---|---|---|---|
| AG-UI | An event protocol between an agent backend and a frontend: run lifecycle, text deltas, tool call start, args, end and result, state snapshots and JSON Patch deltas, activity, reasoning, sub-agents, custom events ([events](https://docs.ag-ui.com/concepts/events)); a human-in-the-loop pause ends the run with `outcome: { type: "interrupt" }` and the client resumes with a `resume` array of `resolved` or `cancelled` answers ([interrupts](https://docs.ag-ui.com/concepts/interrupts)) | MIT ([GitHub](https://github.com/ag-ui-protocol/ag-ui)) | 16.2k stars; a CopilotKit project; Pydantic AI listed as first-party | Pydantic AI has `AGUIAdapter` ([Pydantic AI](https://pydantic.dev/docs/ai/integrations/ui/overview/)) | Clients listed for React (CopilotKit), React Native, Kotlin, Rust and more ([AG-UI](https://docs.ag-ui.com/introduction)) |
| A2UI | A declarative format: the agent sends a JSON description built from a catalogue of components and the client draws it natively; "use AG-UI as the pipe, A2UI as the content" ([A2UI](https://a2ui.org/introduction/agent-ui-ecosystem/)) | Apache 2.0 | v0.9.1 with a v1.0 candidate; "early stage public preview"; official renderers for Lit and Flutter, Angular documented, React, SwiftUI and Compose on the roadmap ([GitHub](https://github.com/google/A2UI)); a Compose renderer was announced at I/O 2026 ([Android blog](https://android-developers.googleblog.com/2026/05/android-ai-intelligence-system.html)) | Any | No official React or React Native renderer |
| MCP Apps (and MCP-UI) | A tool declares a `ui://` resource; the host loads its HTML into a sandboxed iframe and talks to it over postMessage | Apache 2.0 ([ext-apps](https://github.com/modelcontextprotocol/ext-apps)); MCP-UI Apache 2.0 (secondary) | Spec 2026-01-26 stable; hosts are Claude, VS Code Copilot, Microsoft 365 Copilot, Goose, Postman ([MCP docs](https://modelcontextprotocol.io/extensions/apps/overview)) | Any MCP server | Built for web hosts; a React Native host would need a WebView; made for third-party servers bringing their own UI, which Sakha does not have |
| Vercel AI SDK UI | A message is a list of typed parts; a tool part moves through `input-streaming`, `input-available`, `approval-requested`, `approval-responded`, `output-available`, `output-error`, `output-denied`; approval is switched on with `toolApproval` and answered with `addToolApprovalResponse` | Apache 2.0 (from memory, not verified) | Version 5 documented ([AI SDK](https://ai-sdk.dev/docs/ai-sdk-ui/chatbot-tool-usage)) | Pydantic AI has `VercelAIAdapter` ([Pydantic AI](https://pydantic.dev/docs/ai/integrations/ui/overview/)) | React hooks; React Native support not checked |
| assistant-ui | React chat primitives (thread, message, composer) with tool calls drawn as components | MIT, 12.4k stars ([GitHub](https://github.com/assistant-ui/assistant-ui)) | Active; a React Native package exists (secondary) | Through the AI SDK or a custom stream | Web first |
| CopilotKit | A frontend stack on AG-UI with generative UI and shared state | MIT, 37.6k stars | Active; React Native supported | Needs a "Copilot Runtime" service between a Python agent and the client ([GitHub](https://github.com/CopilotKit/CopilotKit)) | Adds a Node service we do not run |

### 4.2 What it means

Three things are being mixed under "agent UI", and Sakha needs only two of them.

1. A transport that streams a turn as typed events: we need this.
2. A small set of interaction objects (question, approval, plan, receipt): we need this, and Claude Code's question shape plus the AI SDK's approval states are the public reference.
3. UI composed by the model at run time (A2UI) or shipped by a tool server (MCP Apps): we do not need this, and for approvals we must not have it.
   System design 4.5 says approvals "render the sealed canonical arguments, never a model's summary of them"; a model that composes the card could compose a misleading one.

The safety note that settles the adoption question is Pydantic AI's own: the UI adapters accept approvals from the client, and "approval guards against model behavior without human consent but is not an authorization boundary" ([Pydantic AI](https://pydantic.dev/docs/ai/integrations/ui/overview/)).
Our approvals are rows in Postgres decided through `POST /v1/approvals/{id}` and executed by `Guard`; a protocol that carries the decision inside the chat stream would weaken that.

Recommendation: keep our own typed card schema in Pydantic, exported through OpenAPI into `packages/ts-core` as today, and stream turns as server-sent events whose names follow AG-UI where they overlap.
Following AG-UI's names costs nothing and leaves the door open to mounting `AGUIAdapter` beside our endpoint later, for example to try an off-the-shelf chat component.
No new dependency enters the clients.

## 5. Cross-device behaviour that makes it production grade

### 5.1 Offline capture and idempotent replay

- The IETF `Idempotency-Key` header never became an RFC: draft 07 is an expired Internet-Draft ([IETF](https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/)).
  The pattern is still the right one; it just has no standard to cite.
- Background Sync exists only in Chromium ([MDN](https://developer.mozilla.org/en-US/docs/Web/API/Background_Synchronization_API)), so every client must also flush its queue on open and on regaining the network.
- Android gives no guaranteed background time; queued work should go through WorkManager with a network constraint, which is what FCM's own guidance says for anything beyond showing the notification ([Firebase](https://firebase.google.com/docs/cloud-messaging/android/message-priority)).

### 5.2 Push with actions and inline reply

- Android: up to three action buttons, and a direct reply field through `RemoteInput`; after a reply the app must update the notification to hide the reply box ([Android](https://developer.android.com/develop/ui/views/notifications/build-notification)).
- Expo: categories carry `buttonTitle`, an optional `textInput` for inline reply, and `opensAppToForeground`; a data-only push runs a registered task in the background; a presented notification can be removed with `dismissNotificationAsync`; remote push on Android needs a development build ([Expo](https://docs.expo.dev/versions/latest/sdk/notifications/)).
  We already ship a development build and already use categories for Done and Later.
- FCM: normal priority waits for Doze to end; high priority wakes the device and must lead to a notification the person sees, judged over 7 days per app instance, or it is downgraded ([Firebase](https://firebase.google.com/docs/cloud-messaging/android/message-priority)).
  So "a question is waiting" may be high priority, and "that question was answered elsewhere" must be normal priority.
- Lock screen: a notification is public, private (icon and title only, with an optional public version) or secret, and the person can override it per channel ([Android](https://developer.android.com/develop/ui/views/notifications/build-notification)).
- Web: action buttons are not Baseline and there is no inline reply ([MDN](https://developer.mozilla.org/en-US/docs/Web/API/Notification/actions)).
- Desktop: no action buttons through Tauri, and on Windows only an installed app can notify ([Tauri](https://v2.tauri.app/plugin/notification/)).
- A force-stopped app receives no FCM messages, which is what an OEM "battery saver" kill amounts to on some phones (from memory, not verified; test on Xiaomi and Samsung).

### 5.3 Accessibility, low-end performance, Devanagari

- WCAG 2.2 success criterion 2.5.8 (AA): "The size of the target for pointer inputs is at least 24 by 24 CSS pixels", with spacing, inline and essential exceptions ([W3C](https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html)).
  Android's own guidance is 48 dp (from memory, not verified); use 48 dp on the phone and 24 px as the floor on web and in the pill.
- Android 17 hands text-change types to screen readers automatically for a standard `TextView` ([Android 17](https://developer.android.com/about/versions/17/behavior-changes-17)); a React Native text input is one.
- Play's bad-behaviour thresholds: user-perceived crash rate 1.09% overall and 8% on any one phone model; ANR rate 0.47% and 8%; excessive partial wake locks 5%; start-up counts as slow at 5 s cold, 2 s warm, 1.5 s hot; from February 2027 memory enters store visibility, with a 2.00 GB foreground limit on a 4 GB phone ([Android vitals](https://developer.android.com/topic/performance/vitals)).
  The per-model 8% rule matters for us: a crash that hits one popular Redmi model can cut visibility on that model alone.
- Devanagari: Android's system font covers it; if a font is bundled, Noto Sans Devanagari is under the SIL Open Font License ([Wikipedia](https://en.wikipedia.org/wiki/Noto_fonts), secondary), which ADR 0014 must list before it ships.
- React Native on Android clips text when `lineHeight` is tight ([issue 49886](https://github.com/react/react-native/issues/49886), [issue 53344](https://github.com/react/react-native/issues/53344), secondary); Devanagari marks above and below the line make it more likely, so the ratio in `packages/ui` (1.5) should be checked with Nepali text on a device.
- Input: Gboard offers Nepali in romanised, "ABC to Nepali" transliteration, traditional and handwriting layouts ([guide](https://www.geekymaster.com/nepali-typing-on-mobile-using-gboard-apps/), secondary), and many people type Nepali in Latin letters; the client has nothing to build, the model must read romanised Nepali (suite S14 in report 14).

## 6. Per-platform master table

Verdicts: Now (build during Phase B because daily use needs it), Next (first after the brain gate), Later, Never.

| Capability | Android | iOS | Windows | macOS | Linux | Web | Policy or consent cost | Verdict |
|---|---|---|---|---|---|---|---|---|
| Typed capture (text) | Built | PWA | Built | Same code | Built | Built | None | Done |
| Share into Sakha | Text built; files and images missing | Share extension | File drop built | Same | Same | Share target, Chromium only | None | Now (Android files) |
| One-tap entry | Tile built; widget parked | Controls, Action Button | Hotkey, tray | Same | Tray; compositor keybind | Installed PWA icon | None | Now (Linux summon) |
| Answer a question or approval | App card; inline reply in notification | PWA card | Pill card | Same | Same | Card | None | Now |
| Server push | FCM | Web push from Home Screen; APNs later | Pill polls while running; Store app can notify | Same | Same | Web Push | FCM token is a device identifier on the Data safety form | Now |
| Calendar | Phone's calendar provider, one permission | EventKit | - | - | - | Google API (built) | Android: runtime permission and Data safety; Google API: sensitive-scope verification (report 06) | Next (provider), built (API) |
| Screen on demand | Assistant role gives the current screen on invoke | App Intents on-screen awareness, own app only | Region screenshot | Region screenshot, Screen Recording permission | Portal | Extension, current page | Untrusted content; taints the turn (ADR 0010) | Next |
| Active app and window title | Usage access (time per app only) | No | Free | Accessibility permission | X11 only | - | Opt-in, denylist (report 06) | Later |
| Notification text of other apps | Possible | No | No | No | No | No | Prominent disclosure; other people's words | Later, and only if interviews ask for it |
| Health data | Health Connect | HealthKit | - | - | - | - | Play declaration per data type | Later |
| Browser history, current page | No API | No API | Extension | Extension | Extension | - | Chrome Web Store single purpose, strictly necessary | Later (ADR 0012) |
| Voice note and dictation | Microphone FGS | In-app | Rust audio | Rust audio | Rust audio | Own speech route | FGS declaration on Play | Next (ADR 0007) |
| Wake word | Opt-in FGS | No | Opt-in | Opt-in | Opt-in | No | Report 05 | Later |
| On-device LLM | Flagships only, no Nepali | Apple silicon | - | - | - | - | - | Never as a dependency |
| Exposed to the system agent | AppFunctions (experimental) | App Intents | - | - | - | - | None yet | Later (when beta) |
| Accessibility harvesting, SMS, scraping | Never | Never | Never | Never | Never | Never | ADR 0012; Play forbids autonomous Accessibility use | Never |
| Updates | Play | App Store | Store (MSIX) or Tauri updater with a signed manifest | Tauri updater | AppImage | Deploy | Updater key custody | Next |
| Signing | Play App Signing | Apple | Store re-signs, or OV | Developer ID | - | - | Section 3.3 | Next |

## 7. My design: information architecture for Sakha

Everything in this section is my design, built on the facts above and on what the repo already has.

### 7.1 One prompt object, on every surface

A prompt is anything Sakha needs from the person before it can go on.
It lives in one table and one endpoint, and every client draws it from the same generated type.

| Kind | Fields | Answer | Where it may be answered |
|---|---|---|---|
| `question` | `id`, `header` (12 characters at most), `prompt`, `options` (2 to 4, each `id`, `label`, `description`), `multi`, `allow_other` (always true), `why` (the capture or fact that raised it, by id), `expires_at`, `defer_to` (the next ritual) | Option ids, or free text, or "not now" | Everywhere, including an Android notification |
| `approval` | Today's `ActionCard`: tool, canonical args, names, provenance, tainted, reason, expiry | Approve, reject, or edit then approve | In an app or the web, on an unlocked device, with the arguments in view; never from a notification button |
| `confirm_fact` | Fact id, text, source | Yes, no, correct | Everywhere |
| `plan` | The day's three, each with the goal it serves | Accept, swap, edit | Phone and web |

Rules.
One question per turn and three a day outside rituals, as system design 4.5 already says; the limits are enforced on the server, so no client can show more.
"Other" is always present and "not now" is always present; "not now" moves the question to the next ritual, it does not delete it.
The first answer wins: a second device that answers gets the stored answer back with a "you already answered this on your phone" state, never an error.
A card is data, never markup: the server sends no HTML and no component tree, and a client that meets an unknown kind shows "Open in Sakha on the web" instead of failing.
Option labels written by a model are still Sakha's words, but an option that quotes untrusted content (a calendar title, a line from a PDF) is marked as a quote, as the approval card already marks untrusted arguments.

Against the `ask_user` work in progress (section 1), this adds four things and changes nothing it decided.
A one-line `description` per option, as Claude Code has, for choices that need a consequence spelled out ("Move it to Friday - you lose the morning block").
A `why` reference to the capture or fact that raised the question, so the card can show "about your note from 14:10".
"Not now" as a deferral to the next ritual, distinct from skip.
One inbox response that returns questions, approvals and facts to confirm together, so each client has one badge and one list; the separate endpoints can stay underneath.
The 24-character header is fine; Claude Code's 12 is tuned to a terminal chip.

### 7.2 A streamed turn

`POST /v1/chat` gains a streaming form (server-sent events) with a short fixed vocabulary: `turn.started`, `text.delta`, `tool.status` (tool name and state only), `citation`, `card` (a whole prompt object), `turn.done`, `error`.
Where AG-UI has the same idea, use its meaning: `text.delta` is `TextMessageContent`, `tool.status` is the tool call lifecycle, `card` is an interrupt.
The non-streaming response stays, for the pill and for tests.
On a patchy connection the client reconnects with the turn id and receives the finished turn, since turns are stored server-side already.

### 7.3 Screens: the minimum set

| Job in the life loop | Screen or component | Web | Phone | Pill |
|---|---|---|---|---|
| Capture | Capture box with attach, paste, voice note later | Today | Today, share sheet, tile | The whole pill; file drop |
| Understand (visible result) | "Last capture" receipt: what was sorted where, with undo | Today | Today | One line under the box |
| Clarify, approve | "Needs you" inbox: questions, approvals, facts to confirm, with a count badge | A page, and a strip on Today | A tab badge and a strip on Today; notifications | One card at a time under the box; a dot on the tray icon |
| Plan | Morning plan card: three priorities, each naming its goal | Today | Today; the morning notification opens it | No |
| Act | Receipts with undo for reversible steps; audit list | Chat and What Sakha knows | Chat | No |
| Review | Evening check-in and weekly review as step-by-step rituals | Today | Today (the phone owns rituals) | No |
| Chat | Thread with streamed text, citations and inline cards | Page | Tab | No |
| Goals | The item hierarchy of ADR 0024: vision, goals, projects, next steps; propose and approve decomposition | Page (web owns this) | Read-only list, then edit | No |
| What Sakha knows | Facts by domain with why, correct, confirm, delete; a coverage map showing which life domains have facts, how fresh they are and where Sakha is guessing | Page (web owns this) | Tab, simplified | No |
| Sources and connections | Connected accounts, what each may read, last sync, disconnect; later the extension and device permissions | Page | Device permissions only | Tray: sign in, mute |
| Files | Uploaded documents and links, whose words they are, delete | In What Sakha knows or its own page | Picker and list | Drop only |
| Settings | Ritual times, quiet hours, nudge budget, language, export, delete account, debug sharing | Page | Page, including delete account | Tray: shortcut, start at login |

Which surface owns which job.
The pill owns capture and answering one question, and nothing else; it never shows an approval for a send, a share, a purchase or a delete, it shows "review on your phone or the web".
The phone owns rituals, notifications and quick answers.
The web owns review, goals, memory, connections and anything with a table in it.
Each surface may read what another owns, but only the owner needs the full editing UI in v1.

### 7.4 Notifications and clearing

- The server becomes the sender for anything it raises (a question, an approval, a late answer, a nudge); the phone keeps its local schedule for ritual times so rituals still fire with no network.
- A push carries an opaque prompt id, a kind and a generic line ("Sakha has a question for you"); the client fetches the content with its own token.
  Nothing a push service could read is ever in the payload, in the spirit of ADR 0020.
- Android: a `question` with two or three options shows them as action buttons, or an inline reply for free text; an `approval` shows one button, "Review", and private lock-screen visibility.
- When a prompt is resolved or expires, the server sends a normal-priority message to the person's other devices, and each removes its notification by prompt id; a stale tap opens the card in its answered state.
- Quiet hours and the daily nudge budget are applied on the server before sending, in the person's time zone, as `may_nudge` does today; a reminder the person asked for ignores quiet hours, as it does today.
- A reminder at a stated time is sent by server push at that time and also scheduled locally as a fallback; `USE_EXACT_ALARM` is not requested, because Play reserves it for alarm and calendar apps.
- No persistent foreground service, no polling on the phone, no Live Update for reminders.

### 7.5 Offline and sync rules

- Every capture gets a client-generated UUIDv7 before it is sent; the API stores it unique per user and returns the first result on any replay.
- The phone and the pill keep unsent captures in a small local queue, sealed with a key from the Android Keystore or the OS keychain, shown as "waiting to send" in Today, flushed on open, on network return and by WorkManager on Android.
- Item actions (done, snooze, drop) queue the same way and are safe to replay; the server's state wins on conflict and the client re-reads.
- Prompts are first-answer-wins on the server (section 7.1); approvals are never queued offline, because an approval must be given against arguments the server holds now.
- No CRDTs and no client database of memory: memory stays sealed on the server (ADR 0021), and clients cache only what one screen needs.

### 7.6 Ranked build list, with what can be verified without a physical device

| Rank | Work | Why this rank | Verified without a device | Needs a device or an account |
|---|---|---|---|---|
| 1 | Finish the question card (in progress, section 1) and put it with approvals and facts to confirm behind one inbox; the same card on the phone and in the pill from `ts-core` types | It is the founder's ask and B5 (#117) needs somewhere to put its one question | Fully: pytest, Playwright, jest, vitest, Rust tests against the e2e server | Nothing |
| 2 | Streamed turns with typed events | Makes chat feel alive on slow links; small | Fully | Real network feel on Ncell or NTC |
| 3 | Client capture id and idempotent replay; offline queue on phone and pill | Patchy connectivity is the Nepal default; a lost capture breaks the habit | Server and queue logic fully; emulator with airplane mode through `adb` | Doze and OEM kill behaviour |
| 4 | Push: device tokens, FCM and Web Push senders, generic payload, clear on answer, inline reply and option buttons on Android | Without it questions wait unseen (A-29 already asks for late-answer notifications) | Server logic; Web Push in desktop Chromium; emulator with Play services for FCM | Delivery on Xiaomi and Samsung, force-stop behaviour, iOS Home Screen push |
| 5 | Web app as a PWA: manifest, icons, service worker for push and an offline shell | The iPhone client for now, and desktop notifications for free | Playwright and Lighthouse in Chromium | An iPhone |
| 6 | Store gates: "report this reply" in both chats, delete account in the Android app, Data safety form answers written down | Play requires all three before any listing | Fully | Play Console account |
| 7 | Android share target for images, PDFs and files into the existing upload path | ADR 0025's "one inbox on every surface" | Emulator through `adb shell am start` | Share from real apps |
| 8 | Summon the pill without a global shortcut: single-instance plus a `--capture` argument, so any compositor keybind works | The founder's own desktop is Wayland | On the founder's machine | Other desktops |
| 9 | Accessibility and script pass: labels, 48 dp targets, font scaling to 200%, Nepali text at the token line height, contrast (already tested) | Cheap now, expensive later | axe in Playwright; TalkBack and font scale on the emulator; screenshots | A real small screen |
| 10 | Goals page and the coverage map on the web | B2 and B5 need them to be seen | Fully | Nothing |
| 11 | Windows through the Store: MSIX build, updater off in that build, listing | Removes the signing blocker without a foreign entity | Package build in CI on a Windows runner (not our gate; ADR 0023) | A Windows machine and a Partner Center account |
| 12 | Tauri updater for direct downloads, with the key held offline | Needed once anyone outside the founder installs it | Signature check in tests | A release host |
| 13 | Android calendar provider read, as an alternative to the Google connection | No OAuth verification, covers non-Google calendars | Emulator with a seeded calendar | Real accounts |
| 14 | Assistant role with on-demand screen context | Strong entry point; needs a founder decision on screen content | Partly on the emulator | The power-button gesture on real phones |
| 15 | AppFunctions for capture and "my plan today" | Only when the library reaches beta | Its test agent ([Android blog](https://android-developers.googleblog.com/2026/05/android-ai-intelligence-system.html)) | An Android 16 phone with Gemini access |
| 16 | Home screen widget (parked branch), Chrome extension, usage access, Health Connect, notification listener | After the brain gate and only as interviews justify | - | - |

Ranks 1 to 3 and 6 fit inside A-29 ("surfaces for daily use run alongside") because the founder's daily use needs them; the rest waits for the brain gate.

## 8. What reports 05 and 09 now get wrong or leave open

| Report | Statement | Now |
|---|---|---|
| 05 section 5.4 and risk table | Microsoft Store MSIX signing "unverified"; OV certificates "a few hundred USD per year; unverified" | Verified: the Store re-signs MSIX for free, worldwide; OV is USD 150 to 300 a year with a hardware-held key; EV no longer skips SmartScreen ([Microsoft Learn](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options)); Tauri cannot produce MSIX itself |
| 05 TL;DR 9 | "Plan the legal entity ... or a CA-issued certificate early" | No longer the only path: the Store route needs neither; the Artifact Signing country list in 05 is still correct |
| 05 section 3.3 | ChatGPT and Perplexity as default assistants "unverified" | Confirmed by secondary sources ([How-To Geek](https://www.howtogeek.com/set-chatgpt-default-voice-assistant-on-android/)); neither has a hotword there |
| 05 section 3.3 | Lists Android 15 and 16 audio rules | Add Android 17: any background audio, including spoken replies, needs a foreground service with while-in-use capability or is blocked silently ([Android 17](https://developer.android.com/about/versions/17/behavior-changes-17)) |
| 05 section 4.2 | Notification listener "policy details unverified" | The User Data policy's prominent disclosure rule applies; no separate declaration found (still not verified as absent) |
| 05 TL;DR 3 and section 5.2 | "Linux Wayland is hostile to overlays and global hotkeys" | Half stale: the XDG GlobalShortcuts portal exists on GNOME 48, KDE Plasma 6 and Hyprland (secondary), but Tauri's plugin does not use it; overlays are still compositor-specific |
| 05 section 3.2 | iOS 27 "Extensions" for third-party AI apps, not verified | Still not verified; Apple's own text speaks of models inside apps and of App Intents, not of choosing another assistant |
| 05 section 9 | Play's 12-tester rule as the launch risk | Add developer verification: live in four countries since 2026-09-30, worldwide in 2027 |
| 05 section 4.2 | "Health Connect, contacts, calendar, media: user-granted, workable" | Sharper: the calendar provider needs one runtime permission and no Google verification |
| 09 | Whole report | Nothing found wrong; WorkOS facts were not re-checked; open addition: how the loopback listener and keychain behave inside an MSIX container |
| ADR 0008 (from report 02) | "a Tauri 3 alpha started 2026-09-13" | Could not confirm: Tauri's release page lists only 2.x, latest 2.12.0 of 2026-09-26 |

## 9. Risks and open questions

### 9.1 Risks

| Risk | Effect | Mitigation |
|---|---|---|
| Push payloads pass through Google, Apple and browser push services | Content exposure if we put text in them | Opaque ids only; content fetched with the device token |
| OEM battery managers stop FCM delivery or local alarms | A question or reminder never arrives | Server push plus local fallback; onboarding step for battery exemption; a "last delivered" check shown in settings |
| Answering from the lock screen | Someone else answers for the person | Questions only, never approvals; private visibility; approvals need the unlocked app |
| The assistant role makes Sakha eligible for SMS and call log permissions | A later temptation that ADR 0012 forbids | State the ban in the privacy policy and never declare the permissions |
| Play rejects for missing report action, in-app deletion or a thin Data safety form | Launch delay | Rank 6 before any submission |
| MSIX container breaks start at login, loopback sign-in or the shortcut | Windows release slips | Test on a Windows machine before committing to the Store route; NSIS with an OV certificate is the fallback |
| AppFunctions API changes again before beta | Rework | Wait for beta |
| Gemini's free Personal Intelligence reads Gmail, Photos and YouTube with no setup | Sakha looks data-poor beside it | Compete on the life model, candor, rituals and approvals, not on breadth of data |
| A streamed card schema drifts between three clients | A card renders on one surface and not another | One generated type, a fallback for unknown kinds, and a contract test per client |
| Devanagari clipping or slow start on low-end phones | Poor first impression for the home market | Rank 9; measure cold start on a 4 GB phone |

### 9.2 Not verified in this session

- Whether Nepal is among the "nearly 200 markets" for free Microsoft Store registration.
- Behaviour of start at login, the loopback listener, the keychain and the global shortcut inside an MSIX package.
- OpenAI's own pages (release notes, scheduled tasks) returned 403; the Pulse retirement, the July desktop app and the Atlas shutdown rest on secondary sources and Wikipedia.
- Gemini's release notes page failed to load; proactive Gemini features and the exact Assistant shutdown date are secondary.
- Copilot facts are from search summaries of Microsoft pages, not the pages.
- Whether a third-party app can hold `EXECUTE_APP_FUNCTIONS` and call other apps' functions.
- Whether the assistant role or notification access needs a Play declaration.
- Which devices and languages the ML Kit Prompt API supports today; the page I opened lists neither.
- FCM delivery to a force-stopped app, and how `expo-notifications` date triggers behave without the exact alarm permission.
- Web push delivery and notification clearing on an iPhone Home Screen app.
- Share extension memory limits on iOS; the 48 dp target guidance; the AI SDK's licence; AuthKit passkeys.
- Licences of the server libraries for FCM and Web Push against ADR 0014.

### 9.3 Questions only the founder can answer

1. Windows: go through the Microsoft Store (free, no warning, Store rules and review) or wait for a legal entity and sign direct downloads?
2. May Sakha take the Android assistant role and, when the person invokes it, read the screen in front of them as untrusted content, or is on-screen content out of scope like Accessibility?
3. Push: is it acceptable that Google's FCM and browser push services see that "something from Sakha arrived" at a given time, with no content?
4. May a question be answered from the lock screen, or should every answer need an unlocked phone?
5. Is the installable web app enough for iPhone users (a quarter of Nepal's web traffic, and likely more among global ADHD users) until the brain gate, or should iOS move up?
6. Reading the phone's own calendar on Android means calendar data reaches us without Google's verification: comfortable, or keep everything on the Google connection for one consent story?
7. Which of notification text, app usage and health data, if any, belongs in the product at all?
   Each is possible, each needs its own disclosure screen, and none is needed for the loop.
8. Linux: is "bind a key in the compositor to `sakha --capture`" acceptable for the founder's own desktop, with no portal support?

## Sources

All checked 2026-10-01.

Assistants.
- Claude: [Cowork in the Chrome side panel](https://claude.com/blog/cowork-chrome-side-panel), [quick entry on Mac](https://support.claude.com/en/articles/12626668-use-quick-entry-with-claude-desktop-on-mac), [approvals and user input](https://code.claude.com/docs/en/agent-sdk/user-input), [voice update, 9to5Mac](https://9to5mac.com/2026/07/23/anthropic-upgrades-claude-voice-mode-with-more-powerful-models/), [Dispatch, XDA](https://www.xda-developers.com/claudes-dispatch-feature-turned-my-phone-into-a-remote-control-for-my-entire-workflow/), [Wikipedia](https://en.wikipedia.org/wiki/Claude_(language_model)).
- ChatGPT: [computer use](https://learn.chatgpt.com/docs/computer-use), [ChatGPT Work, MacRumors](https://www.macrumors.com/2026/07/09/openai-chatgpt-work/), [Neowin](https://www.neowin.net/news/openai-launches-chatgpt-work-and-unveils-unified-desktop-app-with-codex-built-in/), [Atlas, Wikipedia](https://en.wikipedia.org/wiki/ChatGPT_Atlas), [Pulse sunset post](https://x.com/ChatGPT/status/2067316962225684888), [record mode, MacRumors](https://www.macrumors.com/2025/07/17/chatgpt-plus-gets-record-mode-macos/), [release notes (403)](https://help.openai.com/en/articles/6825453-chatgpt-release-notes), [scheduled tasks (403)](https://help.openai.com/en/articles/10291617-scheduled-tasks-in-chatgpt).
- Gemini: [Personal Intelligence global, 9to5Google](https://9to5google.com/2026/04/14/gemini-personal-intelligence-global/), [India, TechCrunch](https://techcrunch.com/2026/04/14/google-brings-its-gemini-personal-intelligence-feature-to-india/), [Gemini Live on Android](https://www.android.com/articles/gemini-on-android/), [Gemini in Chrome on Android](https://blog.google/products-and-platforms/products/chrome/bringing-chrome-ai-to-android/), [Device assistance](https://support.google.com/gemini/answer/15235441), [Assistant replaced, Aroged](https://www.aroged.com/2026/09/29/gemini-has-completely-replaced-google-assistant-on-android/).
- Microsoft: [Recall privacy](https://support.microsoft.com/en-us/windows/privacy-and-control-over-your-recall-experience-d404f672-7647-41e5-886c-a3c59680af15), [Copilot Vision](https://support.microsoft.com/en-us/microsoft-copilot/using-copilot-vision-with-microsoft-copilot), [Copilot Actions](https://blogs.windows.com/windows-insider/2025/11/17/copilot-on-windows-copilot-actions-begins-rolling-out-to-windows-insiders/), [every Windows 11 PC an AI PC](https://blogs.windows.com/windowsexperience/2025/10/16/making-every-windows-11-pc-an-ai-pc/), [Recall filter test, Tom's Hardware](https://www.tomshardware.com/software/windows/microsoft-recall-screenshots-credit-cards-and-social-security-numbers-even-with-the-sensitive-information-filter-enabled).
- Apple: [Siri AI, September 2026](https://www.apple.com/newsroom/2026/09/siri-ai-a-profoundly-more-capable-and-personal-assistant-is-here/), [developer frameworks, June 2026](https://www.apple.com/newsroom/2026/06/apple-aids-app-development-with-new-intelligence-frameworks-and-advanced-tools/), [Live Activities](https://developer.apple.com/documentation/activitykit/displaying-live-data-with-live-activities), [Declarative Web Push](https://webkit.org/blog/16535/meet-declarative-web-push/), [web apps in iOS 26](https://mjtsai.com/blog/2025/10/03/web-apps-in-ios-26/), [PWAs on iOS](https://www.mobiloud.com/blog/progressive-web-apps-ios/).
- Others: [Comet](https://www.perplexity.ai/hub/blog/comet-is-now-available-to-everyone-worldwide), [Comet, Wikipedia](https://en.wikipedia.org/wiki/Comet_(browser)), [Perplexity on the Galaxy S26](https://www.samsung.com/levant/support/mobile-devices/how-to-use-perplexity-on-the-samsung-galaxy-s26-series/), [Raycast for Windows](https://www.raycast.com/changelog/windows), [Granola lawsuit](https://ppc.land/granola-sued-for-recording-meetings-without-consent-to-train-ai-models/), [Limitless and Meta](https://techinformed.com/meta-acquires-limitless-pendant-users-moved-to-free-unlimited-plan/), [Poke in Messages](https://9to5mac.com/2026/06/04/apples-messages-app-on-iphone-now-has-a-third-party-ai-agent/), [Poke and Cognition](https://cryptobriefing.com/cognition-acquires-poke-ai-assistant/), [Dot](https://techcrunch.com/2025/09/05/personalized-ai-companion-app-dot-is-shutting-down/), [Martin](https://tooldirectory.ai/tools/martin), [Sunsama](https://www.sunsama.com/features/daily-planning-and-shutdown), [Motion](https://efficient.app/apps/motion), [Reclaim](https://updates.reclaim.ai/announcements/reclaim-is-now-a-part-of-dropbox), [Amie](https://amie.so/changelog).

Android.
- [AppFunctions](https://developer.android.com/ai/appfunctions), [AppFunctions releases](https://developer.android.com/jetpack/androidx/releases/appfunctions), [AI on Android from I/O 2026](https://android-developers.googleblog.com/2026/05/android-ai-intelligence-system.html), [App Actions](https://developer.android.com/guide/app-actions/overview), [assistant content](https://developer.android.com/training/articles/assistant), [ChatGPT as default assistant](https://www.howtogeek.com/set-chatgpt-default-voice-assistant-on-android/).
- [ML Kit GenAI](https://developers.google.com/ml-kit/genai), [speech recognition](https://developers.google.com/ml-kit/genai/speech-recognition/android), [Gemini Nano](https://developer.android.com/ai/gemini-nano).
- [Foreground service types](https://developer.android.com/develop/background-work/services/fgs/service-types), [Android 17 behaviour changes](https://developer.android.com/about/versions/17/behavior-changes-17), [Android 17, Wikipedia](https://en.wikipedia.org/wiki/Android_17), [alarms](https://developer.android.com/develop/background-work/services/alarms/schedule), [Live Updates](https://developer.android.com/develop/ui/views/notifications/live-update), [notifications](https://developer.android.com/develop/ui/views/notifications/build-notification), [Health Connect](https://developer.android.com/health-and-fitness/health-connect/get-started), [calendar provider](https://developer.android.com/identity/providers/calendar-provider), [Glance](https://developer.android.com/jetpack/androidx/releases/glance), [Android vitals](https://developer.android.com/topic/performance/vitals).
- Play: [Accessibility API](https://support.google.com/googleplay/android-developer/answer/10964491), [sensitive permissions](https://support.google.com/googleplay/android-developer/answer/9888170), [User Data](https://support.google.com/googleplay/android-developer/answer/10144311), [AI-generated content](https://support.google.com/googleplay/android-developer/answer/13985936), [Data safety](https://support.google.com/googleplay/android-developer/answer/10787469), [target API level](https://support.google.com/googleplay/android-developer/answer/11926878), [developer verification](https://android-developers.googleblog.com/2026/06/android-developer-verification.html).
- [StatCounter Android versions, Nepal](https://gs.statcounter.com/android-version-market-share/mobile-tablet/nepal), [StatCounter vendors, Nepal](https://gs.statcounter.com/vendor-market-share/mobile/nepal).
- [FCM message priority](https://firebase.google.com/docs/cloud-messaging/android/message-priority), [Expo notifications](https://docs.expo.dev/versions/latest/sdk/notifications/).

Desktop.
- Tauri: [updater](https://v2.tauri.app/plugin/updater/), [global shortcut](https://v2.tauri.app/plugin/global-shortcut/), [notification](https://v2.tauri.app/plugin/notification/), [Microsoft Store](https://v2.tauri.app/distribute/microsoft-store/), [Windows signing](https://v2.tauri.app/distribute/sign/windows/), [releases](https://v2.tauri.app/release/), [3.0 milestone](https://github.com/tauri-apps/tauri/milestone/5), [Wayland shortcut issue](https://github.com/tauri-apps/global-hotkey/issues/28), [tauri-windows-bundle](https://github.com/Choochmeque/tauri-windows-bundle).
- Microsoft: [code signing options](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options), [Artifact Signing quickstart](https://learn.microsoft.com/en-us/azure/artifact-signing/quickstart), [free individual registration](https://learn.microsoft.com/en-us/windows/apps/publish/whats-new-individual-developer).
- [Chrome native messaging](https://developer.chrome.com/docs/extensions/develop/concepts/native-messaging).

Web.
- [Chrome Web Store policy updates 2026](https://developer.chrome.com/blog/cws-policy-updates-2026), [Limited Use](https://developer.chrome.com/docs/webstore/program-policies/limited-use).
- MDN: [share_target](https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Manifest/Reference/share_target), [Background Sync](https://developer.mozilla.org/en-US/docs/Web/API/Background_Synchronization_API), [notification actions](https://developer.mozilla.org/en-US/docs/Web/API/Notification/actions), [showOpenFilePicker](https://developer.mozilla.org/en-US/docs/Web/API/Window/showOpenFilePicker), [Web Speech API](https://developer.mozilla.org/en-US/docs/Web/API/Web_Speech_API/Using_the_Web_Speech_API).

Agent UI.
- [AG-UI introduction](https://docs.ag-ui.com/introduction), [events](https://docs.ag-ui.com/concepts/events), [interrupts](https://docs.ag-ui.com/concepts/interrupts), [repository](https://github.com/ag-ui-protocol/ag-ui).
- [A2UI and the ecosystem](https://a2ui.org/introduction/agent-ui-ecosystem/), [A2UI repository](https://github.com/google/A2UI).
- [MCP Apps](https://modelcontextprotocol.io/extensions/apps/overview), [ext-apps repository](https://github.com/modelcontextprotocol/ext-apps).
- [AI SDK tool usage](https://ai-sdk.dev/docs/ai-sdk-ui/chatbot-tool-usage), [Pydantic AI UI integrations](https://pydantic.dev/docs/ai/integrations/ui/overview/), [assistant-ui](https://github.com/assistant-ui/assistant-ui), [CopilotKit](https://github.com/CopilotKit/CopilotKit).

Cross-device.
- [Idempotency-Key draft](https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/), [WCAG 2.2 target size](https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html), [Noto fonts](https://en.wikipedia.org/wiki/Noto_fonts), [React Native text clipping 49886](https://github.com/react/react-native/issues/49886), [53344](https://github.com/react/react-native/issues/53344), [Gboard Nepali layouts](https://www.geekymaster.com/nepali-typing-on-mobile-using-gboard-apps/).
