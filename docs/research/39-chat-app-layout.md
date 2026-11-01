# 39. The phone app laid out like ChatGPT, Gemini and Grok

Written 2026-11-01 by Claude, for the founder's brief of the same day.
The founder asked that the Android app's layout, design and sections follow the ChatGPT, Gemini and Grok Android apps, taking the best of each.
This report records how those three apps are laid out as of 2026-11-01, with sources, and maps each pattern onto what Sakha does.
It is the spec for task A29 in [.convo/claude.md](../../.convo/claude.md).
It changes layout and structure only: the colours and type stay Dusk ([design-system.md](../product/design-system.md), A-90) unless the founder answers Q-70 otherwise.

## 1. What the three apps do (checked 2026-11-01)

### 1.1 ChatGPT (Android)

The home is the chat itself: a top bar, the conversation, and a composer at the bottom.
The composer reads "Ask anything" and holds add, tools, microphone and voice mode buttons; OpenAI's notes say it was streamlined to reduce visual complexity and given a quick-tools menu ([release notes](https://help.openai.com/en/articles/6825453-chatgpt-release-notes)).
The sidebar holds chats and projects, opens floating over the chat and closes itself when you pick a thread ([release notes](https://help.openai.com/en/articles/6825453-chatgpt-release-notes)).
Since November 2025 voice runs inside the chat, not on a separate screen: the reply's words appear while it speaks, you can scroll back, and you tap "end" to go back to typing; the old full-screen orb is a setting, "Separate mode" ([TechCrunch, 2025-11-25](https://techcrunch.com/2025/11/25/chatgpts-voice-mode-is-no-longer-a-separate-interface/), [gHacks](https://www.ghacks.net/2025/11/26/chatgpt-now-lets-you-use-voice-mode-directly-in-chat/)).
The assistant's reply is plain text across the width with an action row under it; the person's own message is a bubble on the right (observed in the app; the release notes do not describe it).

### 1.2 Gemini (Android)

The May 2026 redesign ([Android Authority, 2026-05-18](https://www.androidauthority.com/gemini-app-android-redesign-3668250/)):
- Top bar: a two-line sidebar button, the model picker under a chevron beside it, a temporary chat button top right; the profile picture left the home screen.
- Home: suggestion chips removed in favour of one large greeting that changes each time the app starts.
- Composer: a larger box with three buttons inside it, in order attachments ("+", merged with tools), dictation, Live.
- Sidebar: New chat, Search chats, Images, Videos, Library, Notebooks, recent chats; the account name and picture with a settings gear beside them.

Live is no longer a full screen: a floating pill with the waveform in the centre, screen sharing on one side and a keyboard button (back to typing) on the other, with the app's home still visible behind it ([9to5Google, 2026-04-07](https://9to5google.com/2026/04/07/gemini-live-redesign-android/), [Android Authority](https://www.androidauthority.com/gemini-overlay-and-live-changes-rollout-3658709/)).

### 1.3 Grok (Android)

Voice is an icon at the right end of the message bar, next to the microphone; there is no separate voice switch any more ([Fello AI](https://felloai.com/grok-voice-mode/)).
Earlier chats are behind the menu at the top left, with settings behind a gear at the bottom of it ([Grokipedia](https://grokipedia.com/page/grok-mobile-app), [TechJack Solutions](https://techjacksolutions.com/ai-tools/grok/how-to-use-grok/)).
A setting, "Open App in Voice Mode", makes the app start in voice ([Grokipedia](https://grokipedia.com/page/grok-mobile-app)).
xAI publishes no design notes for the Android app; these sources are guides, not xAI's own.

### 1.4 What all three share

- No bottom tab bar: one chat screen, everything else behind a drawer at the top left.
- The composer is the one big control: a rounded box at the bottom with attach, dictate and voice inside it, and a send arrow that replaces voice once there is text.
- Voice starts only on a tap, and stays over the chat with the words visible, not on a screen of its own.
- An empty chat shows a greeting, not a dashboard.
- Settings are a plain grouped list reached from the account row in the drawer.

## 2. What Sakha has today, and what changes

The phone app (A26, A27) has a bottom bar with Today, Talk, Chat and Knowledge, Settings behind an avatar, and opens on Talk, which starts listening as soon as it shows.
On 2026-11-01 that sent speech from the room to the founder's account as a real turn when the app was opened to look at it.
None of the three apps listens on arrival; this redesign ends that.

Sakha differs from the three in one way that shapes the layout: a person has one conversation with Sakha, not many chats (`GET /v1/chat` reads one history back by `before`).
So the drawer lists Sakha's places, not threads, and the chat shows day dividers instead.

## 3. The layout (the spec for A29)

### 3.1 The chat is home

- The app opens on the chat, scrolled to the latest message, with the composer ready and the microphone off.
- Top bar: the drawer button (two lines) on the left, "Sakha" in the middle, and Today (a calendar icon with today's open count as a small badge) on the right.
- An empty day, before the first message: one large greeting in the person's language ("Namaste" and their first name, or a greeting for the hour), and under it today's plan in one line ("3 things today, the first at 10:00") that opens Today. No suggestion chips.
- Day dividers in the conversation ("Today", "Yesterday", "Thu 30 Oct"), centred and muted.

### 3.2 Messages

- The person's message: a bubble on the right in `surfaceMuted`, the largest radius in the system.
- Sakha's reply: plain text across the width on the background, no bubble, with an action row under the latest reply only (and under any other on a long press): copy, read aloud, report (`/v1/chat/{id}/report`).
- What Sakha shows besides words stays inline as cards between messages: a question (`ask_user`), an approval, a nudge, a citation's source.
  A card is the one element with a border.

### 3.3 The composer

- A rounded box at the bottom, above the keyboard, placeholder "Ask Sakha".
- Inside it, left to right: "+" (a sheet with Document, Photo and Link, the existing upload and link routes), the text field (grows to six lines), dictation (a microphone outline: speech into the field through `/v1/voice/words`, nothing sent until the person taps send), and Live (a marigold circle with the wave glyph).
- With text in the field, Live becomes the send arrow, as in ChatGPT.

### 3.4 Live (voice)

- Tapping Live replaces the composer with a pill over the bottom of the chat, Gemini's floating shape: the filled wave across its middle (the native view from A24 to A28), mute on the left, end (an X) on the right.
- The chat stays visible above: what the person said appears as their bubble, Sakha's reply streams in as text while each sentence is spoken (speech step 1, already built).
- Live never starts without a tap.
  A setting, "Open in Live", off by default, starts it when the app opens, as Grok offers; the voice tile and a shared intent may still open Live, since those are taps.
- End or a back press returns the composer.

### 3.5 The drawer

- Opens from the left over the chat (floating, the chat dimmed behind), closes when a place is picked.
- Top: a search field over what Sakha knows (`/v1/memory`).
- Places, in order: Chat, Today, Knowledge, Documents, Connections.
- Bottom: the person's name and initial, with a settings gear beside it (Gemini's account row).

### 3.6 The other screens

Each is a full screen with a back arrow at the top left, opened from the drawer:
- Today: the morning plan and items, as now, with done, snooze and drop.
- Knowledge: facts, people and days, as now.
- Documents: the uploaded files, as now.
- Connections: Google Calendar, as now.
- Settings: a grouped list in ChatGPT's style: Account, Voice (language, speed, "Open in Live"), Notifications, Data (export, the access records, delete account), About.
  Delete account moves here from Knowledge, where it is today; Google Play requires an app that creates accounts to let people start deleting their account from inside the app ([Play Console Help, checked 2026-11-01](https://support.google.com/googleplay/android-developer/answer/13327111)).

### 3.7 Sign in

A welcome screen in ChatGPT's shape: the name and one line about Sakha at the centre, the sign-in button the app has now at the bottom, then the 18+ confirmation as one screen.

## 4. What does not change

- Dusk's colours, Anek type and the filled wave (A-88, A-90), unless Q-70 says otherwise.
- Every route, safety rule and approval: this is layout only, with no server change.
- The web app; it follows once the phone is accepted, as a separate task.
