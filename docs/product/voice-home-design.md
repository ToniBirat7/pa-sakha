# The voice home: design spec (2026-10-31)

Written by the writer for [ADR 0035](../adr/0035-voice-first-assistant.md) after the founder's first day of use: "the UI is not good; the app should open listening, minimal, best-looking, with proper UI for hearing, for decisions and for Sakha speaking".
Antigravity's report 35 (task A20) checks this spec against how Gemini Live, ChatGPT's voice mode and Google Assistant work and proposes changes; the spec is revised from it, not replaced.
Web builds it first (the writer), Android follows from the same spec (Antigravity, A21).

## The idea in one line

Sakha is a small warm light, a diyo, that wakes when you open the app, grows with your voice, flickers while it thinks and pulses as it speaks; everything else steps back.

Assistants from Google and OpenAI use a blue or white blob.
A lamp's flame is ours: warm, familiar in every Nepali home, calm rather than busy, and it reads in both themes.

## Principles

1. Open listening: the first screen is the voice home, and it starts listening at once where the platform allows (below); typing is one tap away, never hidden.
2. One thing at a time: the screen shows the current exchange only, your words small, Sakha's words large; history lives in Chat.
3. Say what is true: no fake live transcript while recording (the words come back when the clip is heard, about half a second later); the flame shows the level, the label says "Listening".
4. Decisions are big and physical: choices are large numbered cards that can be spoken, tapped or typed; an approval is held, never spoken (ADR 0010).
5. Captions always: every spoken reply is on screen, word by word as it is said where the voice reports word timing.
6. Calm motion: everything moves slowly (240 to 600 ms, ease-out), and with reduced motion the flame only changes brightness.
7. Both scripts are first class: Devanagari gets the same size, weight and line height care as Latin.

## Layout (phone first, 400 px; the same centred column at 520 px on a desktop)

```
+----------------------------------+
| Sakha    TODAY CHAT MEMORY SETTINGS |  top bar: the name, and the pages as quiet links
|                                  |
|  you: "bholi bihana Sita lai..." |  your words: small, muted, one or two lines
|                                  |
|  Sakha:                          |
|  Bholi bihana 9 baje Sita        |  Sakha's words: large serif, the word being said
|  didilai phone garna samjhaunchhu|  in full ink, the rest at 60 percent
|                                  |
|  [1  The dentist on Tuesday   ]  |  choices (when asked): big numbered cards
|  [2  The review with Prakash  ]  |
|                                  |
|            ( flame )             |  the light: 96 px idle, up to 160 px with voice
|            Listening             |  state label, one word
|                                  |
|  [kbd]                    [stop] |  keyboard toggle left; stop speaking or cancel right
+----------------------------------+
```

The keyboard toggle slides a single-line field up from the bottom; sending from it takes the same path as speech.
The top bar holds the name and the four pages as quiet links; Today, Chat, Memory and Settings are the existing pages, each with a small lamp in its corner that opens the voice home again, listening.
The lamp sits in a clay diyo bowl.

Built on web on 2026-10-31 (`apps/web/src/voice/`: `VoiceHome.tsx`, `Flame.tsx`, `Hold.tsx`, `listen.ts`, `speak.ts`, `voice.css`; the journey in `apps/web/e2e/voice.spec.ts`); on Android the Live pill in the chat (`apps/mobile/src/voice/LivePill.tsx`) carries the behaviour since 2026-11-04, when the phone's own copy of this screen was removed as unreachable (report 48 D6).

## The states of the light

| State | Flame | Label | What the person can do |
|---|---|---|---|
| Resting | ember, slow breath (4 s) | "Tap to talk" | tap the light, type |
| Listening | grows and brightens with the input level, a soft halo ring | "Listening" | stop by tap, or silence ends it (1.2 s after speech, A17) |
| Thinking | flame sways, halo turns slowly | "Thinking" | cancel |
| Speaking | pulses on each word boundary | "Speaking" | tap to stop and listen (barge-in) |
| Waiting for a choice | steady, halo points at the cards | "Your choice" | say, tap or type a choice |
| Trouble | dims, no motion | a short sentence ("Could not hear that. Tap to try again.") | tap to retry, type |

## Decisions

A question card becomes a stack of choice cards, each 56 px or taller, with its number in a circle (Devanagari numerals when Sakha asked in Devanagari), read aloud as "one, ..., two, ...".
A spoken or typed choice lights its card for 800 ms before it is sent, so the person sees what was understood; a tap on another card in that time changes it.
A tapped card is sent after 240 ms, enough to see it light (report 35).
"Skip" and "Something else" sit under the cards as quiet text buttons; "Something else" opens the keyboard.
Several answers (K21): each matched card lights, and a "Send these" button confirms.

An approval is one card that says plainly what will happen ("Forget that Asha is your sister"), with the source of any outside words marked, and two controls: "Hold to approve" (a ring fills over 600 ms of pressing; let go early and nothing happens) and "No".
A spoken yes only lights the hold control and says "Hold the button to approve"; nothing is ever approved by voice (ADR 0010, 0035).

## Sakha speaking

Only a voice on the device speaks (`localService` on web, `-local` voices on Android); with none for the reply's script, the caption alone shows and a small note says the reply was not read aloud (A18 adds a server voice).
The reply is spoken sentence by sentence, so stopping is immediate and the caption follows; word timing comes from `boundary` events where the voice sends them, otherwise the sentence lights as a whole.
Choices are read after the reply with a short pause; an approval is read as "This needs your OK: <summary>. Hold the button to approve."

## Opening and listening at once

- Android: the app opens to the voice home and starts listening once the microphone is allowed; the first time, a single screen explains why Sakha listens and asks for the microphone.
- Web: Chrome speaks only after a tap on the page, and asks for the microphone on first use, so the home opens resting with "Tap to talk"; after that first tap in a visit, closing and opening the home starts listening at once.
  Where the microphone was already allowed (`navigator.permissions`), the home starts listening on open and the first tap anywhere unlocks speech.
- The assistant gesture and "Talk to Sakha" shortcut open the home listening.

## Look

- Dark is the home's own look in both themes (ink `#14110F`, the flame from `#FFB547` to `#FF7A2F` with a white-gold core); Today, Chat, Memory and Settings keep the light and dark themes.
- Type: Mukta for the interface (Latin and Devanagari, made for Nepali) and Martel for Sakha's words (a serif in both scripts), both under the SIL Open Font License, which ADR 0014 does not list yet (open question for the founder); until it is allowed, Noto Sans and Noto Serif Devanagari, already on Android and most Linux desktops.
- Sakha's words 26 px on phones (line height 1.45, and 1.6 with a little padding when the reply is in Devanagari, whose marks sit above the headline and below the line), your words 15 px, labels 13 px with 0.08 em tracking in capitals.
- Colour contrast holds WCAG AA on the dark ground; the flame is decoration, every state also has its label.

## What is measured before it ships

- The web home's added weight within the gate's budget; the flame is CSS and one small canvas or SVG, no animation library.
- 60 frames a second on the founder's phone while listening (the level meter must not re-render React per frame: it writes a CSS variable).
- The Playwright journey at 400 px and desktop, light and dark, with reduced motion.
