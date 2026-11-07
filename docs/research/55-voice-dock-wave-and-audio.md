# 55. The voice dock: a fluid wave driven by real sound, and voice that always plays

Asked 2026-11-07 by the founder after the new wave shipped (11f060e): "the UI for the wave form is not there", and before it, the Apple iOS 11 Siri wave, "two states, idle and active", "intuitive and beautiful".
This report reads the wave, the dock, the player and the Talk route as they stand at 4e275a5, the open-source Siri ports and Android's own texts, and says what to build in what order.
Every external fact was checked on 2026-11-07; a line marked "unconfirmed" comes from a secondary source, from memory, or from reading our code without running it on the phone.

## 1. The short answer

Today's wave is drawn right and sized wrong: at rest its ribbons reach 2.8 dp above the centre line (`SakhaWaveView.kt` lines 302 and 342: `h * 0.46f * amplitude` with `REST_AMP = 0.07f` on an 88 dp canvas), and at the listening floor 6.5 dp (line 244), so on the night ink it reads as a line with a flicker.
While Sakha speaks it is not the voice at all but a metronome: `TalkPill.tsx` line 44 sets `BEAT_MS = 180` and lines 313 to 315 call `wave.current?.beat()` on that interval whatever the audio does, because ExoPlayer over HTTP gives the app no samples.
One more cause to rule out on the phone: `SakhaWaveView.kt` line 139 treats `!ValueAnimator.areAnimatorsEnabled()` as reduced motion, and Android documents that this returns false "by Battery Saver mode being enabled (which disables all animations)", not only at animator scale 0 (ValueAnimator reference), so a phone in Battery Saver shows the still line of lines 285 to 299 with the scale at 1 and reduce motion off (hypothesis, not checked on the founder's phone).
The fix is three things: the iOS 9 wave's numbers (section 2), the phone playing Sakha's voice through its own `AudioTrack` so the wave follows the real sound and the end of playback is a fact rather than a watchdog (section 3), and a dock whose controls match what people learned from Gemini Live and ChatGPT (section 4).
Built the same evening, after this draft and before its build list: the wave was redrawn as three travelling sinusoids under Gaussian windows with `REST_AMP` 0.12 and `ACTIVE_AMP` 0.26 (so the lines it cites have moved), and while Sakha speaks the server sends a `level` event per 80 ms of voice that the phone applies at the player's position, the interim form of option (a) in section 3.1 until the native track of section 3.2 exists; a card's reply is spoken to an open Talk by the server (`talk.tell_talks`) and by the phone (`Chat.sayAside`), the model-free half of section 6.
The build list of section 7 stands, with step 1's numbers to be read against the new constants and step 7 reduced to its tests.

## 2. The Siri wave as the open ports implement it

### 2.1 kopiro/siriwave (MIT, 2.4.0)

The reference port is kopiro/siriwave, MIT (the package's `LICENSE` and `"license": "MIT"` in its package.json, version 2.4.0), with the iOS 9 style in `src/ios9-curve.ts` (the file is shipped in the npm package; GitHub's raw paths answered 404 on the day).
Its constants, read from that file and the built `dist/siriwave.esm.js` (line numbers approximate, from the unnumbered source):

| What | Value | Where |
|---|---|---|
| Curves per colour | random integer in `[2, 5]` (`DEFAULT_NOOFCURVES_RANGES`) | line 28 |
| Final amplitude of a curve | random in `[0.3, 1]` | line 29 |
| Offset along x | random in `[-3, 3]` | line 30 |
| Width (x divisor) | random in `[1, 3]` | line 31 |
| Speed of a curve | random in `[0.5, 1]`, times the controller's `speed` (default 0.2) and `SPEED_FACTOR = 1`, added to the phase each frame modulo 2 pi | lines 32 and 170 |
| Despawn timeout | random in `[500, 2000]` ms after the spawn | line 33 |
| Amplitude ramp | `DESPAWN_FACTOR = 0.02` per frame: a curve rises 0.02 a frame to its final amplitude, and falls 0.02 a frame once its timeout has passed | lines 26, 164 to 166 |
| Attenuation | `globalAttFn(x) = (4 / (4 + x^2))^4` (`ATT_FACTOR = 4`) | line 96 |
| Graph span | `GRAPH_X = 25`: x runs from -25 to 25 in steps of `pixelDepth` (0.02 by default), so about 2,500 points a curve in the browser | line 20 |
| Per point | `y = sum over curves of abs(A_c * sin(verse_c * x_c - phase_c) * att(x_c)) / noOfCurves`, with `x_c = i / width_c - t_c` and `t_c = 4 * (-1 + 2 * c / (n - 1)) + offset_c` (`verse_c` is a random sign) | lines 104 to 118 |
| Height | `0.8 * heightMax * amplitude * y * att(2 * i / 25)`, `heightMax = height / 2 - 6`, `amplitude` the controller's, lerped toward the target at `lerpSpeed` 0.1 a frame | lines 122 and the controller |
| Death and rebirth | when the tallest point falls under `DEAD_PX = 2` px and is falling, `spawnAt = 0` and every curve is spawned again | the draw loop |
| Blend and alpha | `globalAlpha = 0.7`, `globalCompositeOperation` from the options, default `"lighter"` (additive) | lines 150 and 151 |
| Colours | a white support line, then blue `15, 82, 169`, red `173, 57, 76`, green `48, 220, 155`, each a filled closed path drawn up and mirrored down | `getDefinition()` |
| Loudness | `setAmplitude(v)` sets the target; the drawn height is linear in it | the controller |

The author's write-up gives the same mathematics in plain form: the classic style is `y = A * sin(k * x - phi) * (K / (K + x^K))^K` with K = 4, and the iOS 9 style sums several such terms per colour under a global `(K / (K + x^2))^K` and divides by the count so y stays under 1 (freeCodeCamp article).
The Dribbble shot the founder linked (Gleb Kuznetsov for Milkinside, 2017) is a Cinema 4D and After Effects render of the iOS 11 keynote's Siri, not a 2D canvas, so what a phone can draw at 60 Hz without a GPU shader is the iOS 9 wave plus glow; its tags name "blue", "circle", "glow", "lights" and "waves" (secondary, from the search listing).

### 2.2 Android ports

koudle/AndroidSiriWave draws the iOS 9 wave as a native View in Java with `startAnim()` and `setVolume(0 to 100)` settable at any time during the animation; the repository lists no licence, 4 commits and a Chinese README, so it is a reading reference, not a dependency (ADR 0014).
dnkilic/android-siri-wave wraps the JavaScript library in a WebView (`com.dnkilic.waveform:waveform:0.9.3` on jCenter), which is the wrong shape for us.
No Kotlin or Compose port surfaced; our `SakhaWaveView.kt` is already closer to siriwave than either, since its lobes are born and die on their own clocks (lines 142 to 150) and it adds colours with `BlendMode.PLUS` on API 29 and `PorterDuff.Mode.ADD` before (lines 92 to 96).

### 2.3 What to change in SakhaWaveView.kt

Geometry first: siriwave's usable half-height is `height / 2 - 6`, 38 dp of our 88, and its loudest peak is 0.8 of that, 30 dp.
The table gives the ranges as a fraction of that 30 dp reach; the second column is what today's code draws at the same state (lines 242 to 261 and 302).

| State | Today (dp) | Proposed amplitude | Proposed peak (dp) | Phase speed (rad/s) | Curves per ribbon |
|---|---|---|---|---|---|
| Idle (resting, paused, waiting) | 2.8 to 4.9 | 0.18 to 0.30, a breath at 0.2 Hz | 5.5 to 9 | 1.5 | 2 |
| Listening | 6.5 to 40 | 0.30 + 0.70 * voice^0.6 | 9 to 30 | 3 + 5 * voice | 3 to 5 |
| Thinking | 9.7 | 0.26, lobes drawn to the centre (width halved) and the marigold ribbon turned sky | 8 | 7 | 3 |
| Speaking | 13.7 to 36, on a 180 ms beat | 0.30 + 0.70 * env, env the voice's RMS envelope (section 3) | 9 to 30 | 4 | 3 to 5 |
| Trouble | a still 3 dp line in rose at 30% | the same, 2 dp | | | |

"Two states, idle and active" is then true to the eye: idle is a visible, slow, two-curve ribbon, and anything else is the full three-colour wave at three times the height.
The rest of the plan, in the order it is written:

- Keep the ribbons at three, one per token colour (`packages/ui/src/tokens.ts` line 247: marigold `#F4B23E`, rose `#F28C7A`, sky `#8EC5EA`), and give each 2 to 5 sine lobes as siriwave does, in place of today's 3 Gaussian lobes a ribbon (line 341); a lobe is `A * abs(sin(x - phase)) * (4 / (4 + x^2))^4`, which is what reads as the Siri "flame" where a Gaussian reads as a hill.
- Lives: a lobe's amplitude rises at 1.2 a second (siriwave's 0.02 a frame at 60 Hz) to a random final height in `[0.3, 1]`, holds for a random 0.5 to 2 s, and falls at the same rate; respawn the set when the tallest point is under 2 px, so the wave never jumps.
- Points and path: 120 `lineTo` points (line 339) are enough at 88 dp; siriwave's 2,500 are a browser habit; `Path.rewind` as today, no allocation per frame.
- Gradient: keep the vertical `LinearGradient` (lines 160 to 169) but raise the edge alpha from 70 to about 90 and the core from 235 to 240, since the ribbons are now tall enough for the fade to show.
- Blend: `BlendMode.PLUS` is "Adds the source pixels to the destination pixels and saturates the result", API 29 (BlendMode reference); on the night ink three colours add to a near-white centre, which is the Siri look; on a light surface they saturate to white at once, which is why the dock paints its own ink (`Wave.tsx` lines 67 to 70, report 48 D1).
- Glow, three ways: `Paint.setMaskFilter` (a `BlurMaskFilter`) is not hardware accelerated at any API level (the "Support for drawing operations" table shows it unsupported), so it would force a software layer and a CPU blur of the whole canvas every frame; `RenderEffect.createBlurEffect` on a sibling view holding only a copy of the ribbons is GPU blur from API 31 (from memory, unconfirmed); a `RuntimeShader` (API 33, AGSL) can evaluate the three ribbons analytically per pixel from uniforms (amplitudes, phases, offsets, widths for up to 15 lobes) with a `smoothstep` edge, which gives a soft halo for free in one `drawRect` and no `Path` at all, at about 300,000 pixels times 30 transcendental calls a frame on a 3x screen, trivial for a phone GPU (estimate).
- Recommended glow: the `Path` plus `PLUS` wave for every API as the base, and on API 33 and later the same wave drawn by a `RuntimeShader` with the halo; below 33 a second fill of the same ribbon at 1.35 times the height and 0.25 alpha, which under `PLUS` reads as a halo for one extra `drawPath`.
- Thinking: the design system already says "draws in to the centre and travels faster, the marigold harmonics turned sky" (`docs/product/design-system.md` lines 65 to 71); the table above keeps that; the same page's harmonic table (lines 52 to 63) describes the strip that was replaced and should be rewritten to the ribbons.
- Reduced motion stays a still line whose brightness follows the level (lines 285 to 299); Battery Saver should be decided by the founder: either the same still line with a word in Settings, or a 20 Hz wave, since the wave is the only animation on the screen and `areAnimatorsEnabled` is advice, not enforcement (ValueAnimator reference: "should an app wish to show a different experience when animators are disabled").

## 3. Driving the wave with real sound

The microphone already gives a level: `listen.ts` lines 570 to 585 open the echo-cancelled stream and `level()` maps the loudest sample of the last buffer to 0 to 1 (`dBToLevel`, lines 237 to 243), and `TalkPill.tsx` lines 309 to 312 hand it to the wave every 40 ms.
Sakha's voice gives none: `play()` (lines 160 to 179) opens `GET /v1/voice/talk/audio/{token}` in `expo-audio`'s player, an ExoPlayer built with `AudioAttributes.DEFAULT` and `handleAudioFocus = false` (`node_modules/expo-audio/android/src/main/java/expo/modules/audio/AudioPlayer.kt` lines 37 to 39), and the samples never reach the app.

### 3.1 (a) The server sends a level

The server has the PCM (`talk.py` lines 451 to 467 put each `inline_data` chunk into the turn's `Pipe`) and could send an RMS a 20 ms frame as `{"type": "level", "at": <byte offset>, "v": ...}` beside it.
The phone would have to place each level at the moment that byte sounds, but it knows only `player.currentTime` from a status update (the stall watchdog reads it every 250 ms, lines 183 to 198) and nothing of ExoPlayer's buffer ahead of the head, so the wave would lead the voice by the network's and the buffer's delay and drift within a turn; the socket would also carry 50 JSON frames a second.
Not recommended.

### 3.2 (b) A native AudioTrack fed by the socket

The Talk socket already carries binary frames up (`ts-core/src/talk.ts` lines 67 to 70; `talk.py` lines 284 to 290, at most `MOST_FRAME` bytes each) and only JSON down (`talk.ts` lines 101 to 104 drop a non-string message).
Send the voice down the same socket as binary frames with a one-byte kind and a turn number, when the hello says `"audio": "frames"`; the HTTP `Pipe` and `GET /v1/voice/talk/audio/{token}` (lines 99 to 139 and 680 to 699) stay for the web.
On the phone a Kotlin `TalkSpeaker` in the quick-capture module (an Expo `SharedObject` class with `write(bytes: Uint8Array)`, `end()`, `stop()` and an `ended` event; `ByteArray` maps to `Uint8Array` since SDK 50, and `sharedObjectDidRelease` frees the track) owns one `AudioTrack` for the whole Talk session:

- `MODE_STREAM`, 24 kHz mono 16-bit (`speaking.PCM_RATE`, line 220), buffer twice `getMinBufferSize` or 200 ms, whichever is larger, `WRITE_NON_BLOCKING` from the JS thread or blocking writes on a worker.
- `AudioAttributes` with `USAGE_ASSISTANT` ("audio responses to user queries", API 26) and `CONTENT_TYPE_SPEECH`, so Android does not duck it under a notification ("automatic ducking is not performed when the user is listening to speech content").
- The level: RMS of every written 20 ms (480 samples) kept in a ring keyed by frame index; each Choreographer frame reads `getPlaybackHeadPosition()` (a frame counter reset by `stop()` and `flush()`) and gives the wave the level at the head, so the wave matches the loudspeaker within the output latency; the Kotlin side calls `SakhaWaveView.setGlobalLevel` directly, with no JS and no 30 Hz cap to respect.
- The end: `end()` sets `setNotificationMarkerPosition(framesWritten)` (frames in the same wrapping units as the head) and `OnPlaybackPositionUpdateListener.onMarkerReached` emits `ended`; `stop()` is `pause()` then `flush()` ("Any data that has been written but not yet presented will be discarded"), since `AudioTrack.stop()` in stream mode plays out what was written first.

What it removes: the WAV header with no length (`speaking.streamed_wav_head`, lines 456 to 464), the stall watchdog and its 1.5 s and 6 s guesses (`TalkPill.tsx` lines 46 to 55 and 183 to 198), one ExoPlayer and one `MediaSession` built per turn (`AudioPlayer.kt` line 67), the bearer token on an audio GET, the 30 s pipe lifetime (`OPEN_WITHIN_S`), and the race in section 5.1.
What it costs: about 150 lines of Kotlin, a JS wrapper, and frames crossing the bridge at 24 kHz times 2 bytes, 48 KB a second, which the microphone already does upward at 32 KB a second.
The web keeps the HTTP WAV stream; its wave can read a level from the `<audio>` element through a `MediaElementAudioSourceNode` and an `AnalyserNode` in the browser, which the brief leaves for later.

### 3.3 (c) Android's Visualizer

`expo-audio` already has it: `setSamplingEnabled` builds a `Visualizer(ref.audioSessionId)` and emits `audioSampleUpdate` (`AudioPlayer.kt` lines 166 to 181 and 247 to 272), exposed as `useAudioSampleListener` in `build/ExpoAudio.d.ts` line 113.
It needs `RECORD_AUDIO` ("to protect privacy of certain audio data ... the use of the visualizer requires the permission"), which we hold; `MODIFY_AUDIO_SETTINGS` only for session 0.
It is the wrong tool: it captures "partial and low quality" 8-bit unsigned samples at half the maximum rate (10 Hz in expo-audio's code), allocates a `List<Float>` of the capture size per event and sends it through JS, its default `SCALING_MODE_NORMALIZED` makes quiet and loud look the same unless `SCALING_MODE_AS_PLAYED` is set, and it does nothing about the end of a stream.
Not recommended.

### 3.4 Recommendation

Build (b).
It gives the exact level, the exact end, one track a session instead of a player a turn, and the right audio attributes; it is also what a live voice product does (report 43 section 8 already argued for raw PCM on the socket).

## 4. The controls voice apps show in 2026

| App | Bottom controls | Mute and hold | Interrupt | End |
|---|---|---|---|---|
| ChatGPT Voice (in-chat since 2025-11-25) | the waveform button in the composer turns blue; a live transcript scrolls in the chat | a microphone control to mute or unmute | speak over it | an exit control; the older separate mode was a blue orb with mute, video and an X (TechCrunch; OpenAI's help page refused the fetch, so its wording is from search snippets, unconfirmed) |
| Gemini Live | Hold and End as pills "about half the height" of the old circles, labels removed, centred (9to5Google, 2025-03-17); since May 2026 a black ground with four options and a pill-shaped blue waveform bar over them that grows with how loud and how long you speak (Sammy Fans, secondary) | Hold "turns off the mic"; Mute turns it off "but allow Gemini to keep speaking" | "While Gemini is talking, you can interrupt it by talking" | "tap End" or "swipe right"; a transcript follows |
| Siri (iOS 18.1) | no buttons: "a glowing light that wraps around the edge of your screen, animates responsively to the sound of your voice" | | speak | double tap the bottom of the screen to type instead |
| Perplexity | a panel to "mute your microphone, collapse the panel without ending the conversation, or end voice mode"; on Mac a stop button replaces the voice button | mute | by voice (secondary) | end |

The pattern: the wave is the status, the controls are two or three, the microphone's state is one toggle (Mute, or Hold when the session also pauses), End is always there and never doubles as anything, and interrupting is by voice or by tapping the wave, not by a Stop button.
Our dock (`Wave.tsx` lines 84 to 215) already has the shape: a status line, one labelled action and End.
What should change:

- Labels: "Pause" becomes "Mute" when listening (what it does: nothing is sent, lines 337 to 341 of `TalkPill.tsx`), "Resume" becomes "Unmute"; "Start talking" and "Try again" stay.
- The status line shows what is being said, not an instruction: the server already receives the front's `output_transcription` (`talk.py` lines 468 to 469) and sends none of it; a `saying` event with the words so far lets the line read "Sakha: ..." as ChatGPT and Gemini show a transcript, and "Sakha is speaking. Stop to talk over it." (line 378) goes.
- Stop: keep the Stop action while A-96's interrupt-by-talking is off (`live-voice.md` line 74), and let a tap on the wave do the same (it already does, `Wave.tsx` lines 147 to 152); once barge-in is proven, Stop goes and the wave is the interrupt.
- Accessibility, as it stands: both buttons are 48 dp tall (line 259), which is Android's "at least 48dpx48dp" and above WCAG 2.5.8's 24 px; each has an `accessibilityRole` and label (lines 184 to 186, 204 to 206); the status is a polite live region (line 175); the wave is `accessible={false}` with the dock labelled "Talk" (lines 146 to 148); reduce motion is read from `AccessibilityInfo` (lines 109 to 123) and a beat is dropped under it (lines 133 to 136).
- Still owed: the End button's text is `MUTED` on ink (lines 209 to 211), which should be checked against `contrastPairs` since the dock does not go through the palette; and the status line's `minHeight: 44` (line 250) means a one-line status leaves a blank row.

## 5. Reliability of playback

### 5.1 The race between the read fallback and the front's audio

Confirmed from code: `_answer` (`talk.py` lines 378 to 392) sends the tool's answer, sleeps `SAID_WITHIN_S` (4 s, line 67) and, if the turn is still current and `turn.audio == 0`, calls `_finish`, which sends `read` (lines 532 to 533) and `done` (line 534) and replaces `self._turn` with a new `Turn` (`_end_turn`, lines 557 to 560).
If the front begins to say the answer after those 4 s, `_content` (line 440) puts its audio into the new `Turn`, opens a pipe and sends `audio` (lines 462 to 467) after `read` and `done`.
On the phone `read` starts the device's voice (`TalkPill.tsx` lines 200 to 211), `done` sets `turnDone` and `settle()` does nothing while it sounds (lines 137 to 143 and 244 to 248), then `audio` calls `play()`, whose `quiet()` cuts the device's voice mid-word and the front's voice starts the same reply again (lines 121 to 134 and 160 to 179).
When that new `Turn` ends, `_finish` keeps nothing (its `heard` is empty) and sends a second `done`.
Hypothesis: this is what the founder heard as the reply "starting twice" on a slow turn; `test_the_brain_answers_the_tool_and_a_silent_front_is_read_by_the_device` (`test_talk.py` lines 280 to 332) covers only the front that stays silent, not one that starts late.
A second, smaller case: a front that says under `SILENT_BYTES` (9,600 bytes, line 64) still opened a pipe at its first chunk, so `audio` and then `read` both go (lines 462 to 467, 532 to 533) and the phone plays and reads at once, since `read()` stops only `reading.current`, not the player (line 202).
With the native track (section 3.2) the first case closes by construction: the device reads only after the server has ended the turn's audio with an `audio_end` frame, and a late front chunk for a finished turn is dropped by its turn number.
Either way `_answer` should mark the turn `read` so a late chunk of it is discarded rather than started as a new turn (a one-line fix in `_content`).

### 5.2 Audio focus between the recorder and a player a turn

Confirmed from code: `expo-audio` requests focus once per process, on the first `play()` (`AudioModule.kt` lines 467 to 481: `if (!focusAcquired) requestAudioFocus()`), as `AUDIOFOCUS_GAIN_TRANSIENT` with `CONTENT_TYPE_MUSIC` (lines 143 to 184), and releases it when audio is made inactive or the module is destroyed (lines 238 to 241 and 337); the ExoPlayer itself is told not to handle focus (`AudioPlayer.kt` line 39).
Confirmed from Android's texts: focus is about output only, and input is shared by "a prioritization policy that's applied automatically", not by focus (Sharing audio input); our `AudioRecord` on `VOICE_COMMUNICATION` (`AudioStream.kt` lines 141 to 147, the patch in `patches/expo-audio@57.0.5.patch`) is "privacy-sensitive", so even a privileged assistant cannot capture beside it.
So the open recorder and a new player a turn do not contend for focus in our own app; what does follow from the `MUSIC` content type is that a notification ducks Sakha's voice (automatic ducking applies to anything but speech), and from the `MEDIA` usage that Android 12 fades it out when another app takes focus with `AUDIOFOCUS_GAIN`.
Hypothesis, worth one test on the phone: a Talk continued with the screen off on an app targeting Android 15 would be refused focus ("it cannot request audio focus unless it's the top app or running a foreground service"), and `play()` would still run, since the module only logs a failed request (line 180).
The native track changes this to one focus request a session with `USAGE_ASSISTANT` and `CONTENT_TYPE_SPEECH`, released at End, and no `MediaSession` per turn.

### 5.3 The WAV with no length

Confirmed from the founder's test: Android's player never reported the end of a `streamed_wav_head` stream (progress log, day 28 item 13), which is why the watchdog exists.
Media3's `WavHeaderReader` reads the data size as an unsigned int and passes 4,294,967,295 through unchanged; what the extractor then does with it against an HTTP stream of unknown length is not in that file (unconfirmed), and the phone's behaviour says it does not surface an end.
The native track makes the question moot on the phone; the web keeps the header, where Chrome plays it as "until the stream ends" (`speaking.py` line 458, as measured in report 43).

## 6. Card answers spoken

Confirmed from code: `Chat.tsx` `answer()` (lines 341 to 357) posts the choice through `session.answer` (`session.ts` lines 542 to 554, `POST /v1/questions/answers`), the server runs the chat turn on the choice as a typed message (`questions.py` lines 70 to 89, no `spoken=True`), and the phone only `shown()`s the result and reloads; nothing is spoken, even with Talk open.
While Talk is open the `TalkPill` is mounted beside the cards (lines 1202 to 1213) with `speakText` (`speakTalk`, lines 664 to 674), and its `read()` path already does what a card answer needs: `reading.current` makes `sounding()` true, so the microphone's frames are replaced by silence while it plays (lines 279 to 283, line 282) and `settle()` returns to listening at the end.
The build: `Chat.tsx` keeps a `toSay` state set from `answer()` when `live && talkSession` and the turn has a reply (`{id, text, cloud: !turn.provider_data}`, since a reply with a provider's data may only go to a device voice, `talk.py` lines 82 to 84 and 372 to 373); `TalkPill` takes it as a `say` prop and an effect calls `read(say.text, say.cloud)` once per id.
The Live session does not learn of the answer, and need not: the card the front talks from is rebuilt with the last 12 messages at every reconnect (`talk.md` line 9), and the person hears the reply at once.
The same prop serves the `LivePill` path and, later, the web.

## 7. Build list

| Step | What | Hours | Tests |
|---|---|---|---|
| 1 | The wave's numbers (section 2.3): idle 0.18 to 0.30, active floors at 0.30, sine lobes with siriwave's lives, the halo fill below API 33 | 3 | no Kotlin unit tests exist in the module; a screenshot of each state on the phone goes into the progress log; `Wave.test.tsx` (the fallback line) unchanged |
| 2 | Battery Saver: confirm on the founder's phone and decide the still line or a 20 Hz wave | 0.5 | manual |
| 3 | Server: `hello.audio = "frames"`, binary voice frames down the socket with a turn number and an `audio_end`, the `Pipe` untouched for the web; `_answer` marks a read turn so a late chunk is dropped | 3 | `test_talk.py`: a frames hello receives binary frames and `audio_end` and no `audio` URL; a front that starts after `SAID_WITHIN_S` is dropped and `done` comes once; the existing late-tap test (lines 658 to 685) still passes |
| 4 | Kotlin `TalkSpeaker`: `AudioTrack` as a SharedObject with `write`, `end`, `stop`, the RMS ring, the marker, and the level into `SakhaWaveView` | 6 | manual on the phone; `tools/check.sh mobile` for the bundle |
| 5 | `TalkPill` on the speaker when the module exists, the HTTP player kept for Expo Go and the web; the watchdog and `BEAT_MS` go | 4 | `TalkPill.test.tsx`: frames reach `write`, `audio_end` then `ended` returns to listening with no timer, Stop calls `stop` and sends `stop`, silence frames while it sounds; the watchdog test (lines 147 to 189) moves under the fallback player |
| 6 | `saying` transcript events and the status line as a transcript; Mute and Unmute labels | 3 | `test_talk.py` asserts `saying` text in order; `TalkPill.test.tsx` shows it and the labels |
| 7 | Card answers spoken (section 6) | 3 | `Chat.test.tsx`: answering a card while live passes the reply to the pill; `TalkPill.test.tsx`: `say` calls `speakText` and the frames are silence meanwhile |
| 8 | Glow as a `RuntimeShader` on API 33 and later | 4 | manual; a screenshot beside step 1's |
| 9 | Design system page: the ribbon table in place of the harmonics; a note in `talk.md` on the frames path | 1 | `tools/check.sh docs` |

About 28 hours in all, steps 1 and 2 first since they answer "not there" today, steps 3 to 5 as one change gated together, the rest in any order.

## Sources

- kopiro/siriwave, the repository: https://github.com/kopiro/siriwave (checked 2026-11-07).
- siriwave 2.4.0 on npm, `package.json` (MIT) and `src/ios9-curve.ts`: https://cdn.jsdelivr.net/npm/siriwave@2.4.0/src/ios9-curve.ts and https://unpkg.com/siriwave/package.json (checked 2026-11-07).
- siriwave README, the options table: https://raw.githubusercontent.com/kopiro/siriwave/master/README.md (checked 2026-11-07).
- "How I built the SiriWaveJS library: the math and the code" (the author): https://www.freecodecamp.org/news/how-i-built-siriwavejs-library-maths-and-code-behind-6971497ae5c1/ (checked 2026-11-07).
- koudle/AndroidSiriWave: https://github.com/koudle/AndroidSiriWave (checked 2026-11-07).
- dnkilic/android-siri-wave: https://github.com/dnkilic/android-siri-wave (checked 2026-11-07, from the search listing).
- The founder's reference, Gleb Kuznetsov for Milkinside, "Apple iOS11 Siri visual effect motion": https://dribbble.com/shots/3546148-Apple-iOS11-Siri-visual-effect-motion (the page refused the fetch; details from the search listing, checked 2026-11-07).
- Android BlendMode (PLUS, API 29): https://developer.android.com/reference/android/graphics/BlendMode (checked 2026-11-07).
- Android hardware acceleration, "Support for drawing operations": https://developer.android.com/topic/performance/hardware-accel (checked 2026-11-07).
- Android RuntimeShader (API 33): https://developer.android.com/reference/android/graphics/RuntimeShader (checked 2026-11-07).
- Android ValueAnimator.areAnimatorsEnabled: https://developer.android.com/reference/android/animation/ValueAnimator (checked 2026-11-07).
- Android AudioTrack: https://developer.android.com/reference/android/media/AudioTrack (checked 2026-11-07).
- Android AudioAttributes (USAGE_ASSISTANT, CONTENT_TYPE_SPEECH): https://developer.android.com/reference/android/media/AudioAttributes (checked 2026-11-07).
- Android audio focus: https://developer.android.com/media/optimize/audio-focus (checked 2026-11-07).
- Android sharing audio input: https://developer.android.com/media/platform/sharing-audio-input (checked 2026-11-07).
- Android MediaRecorder.AudioSource (VOICE_COMMUNICATION): https://developer.android.com/reference/android/media/MediaRecorder.AudioSource (checked 2026-11-07).
- Android Visualizer: https://developer.android.com/reference/android/media/audiofx/Visualizer (checked 2026-11-07).
- Android, make apps more accessible (48 dp targets): https://developer.android.com/guide/topics/ui/accessibility/apps (checked 2026-11-07).
- WCAG 2.2, Understanding 2.5.8 Target Size (Minimum): https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html (checked 2026-11-07).
- Expo Modules API (View, Prop, Events, Function, byte arrays): https://docs.expo.dev/modules/module-api/ (checked 2026-11-07).
- Expo shared objects: https://docs.expo.dev/modules/shared-objects/ (checked 2026-11-07).
- Media3 WavHeaderReader: https://raw.githubusercontent.com/androidx/media/release/libraries/extractor/src/main/java/androidx/media3/extractor/wav/WavHeaderReader.java (checked 2026-11-07).
- Gemini Apps Help, "Talk naturally with Gemini Live": https://support.google.com/gemini/answer/15274899 (checked 2026-11-07).
- 9to5Google, "Gemini Live gets more compact interface", 2025-03-17: https://9to5google.com/2025/03/17/gemini-live-compact-interface/ (checked 2026-11-07).
- Sammy Fans, "Google quietly refreshing Gemini Live with new interactive UI", 2026-05-14: https://www.sammyfans.com/2026/05/14/google-quietly-refreshing-gemini-live-with-new-interactive-ui/ (secondary; the page refused the fetch, details from the search listing, checked 2026-11-07).
- TechCrunch, "ChatGPT's voice mode is no longer a separate interface", 2025-11-25: https://techcrunch.com/2025/11/25/chatgpts-voice-mode-is-no-longer-a-separate-interface/ (checked 2026-11-07).
- OpenAI Help, "ChatGPT Voice": https://help.openai.com/en/articles/8400625-voice-mode-faq (the page refused the fetch; wording from search snippets, unconfirmed, checked 2026-11-07).
- Apple Support, "About iOS 18 Updates" (iOS 18.1 Siri): https://support.apple.com/en-us/121161 (checked 2026-11-07).
- Perplexity Help Center, voice mode on the web and Mac app: https://www.perplexity.ai/help-center/en/articles/2026110501-how-to-use-voice-mode-on-the-web-and-mac-app (checked 2026-11-07).
- TechPP, "Perplexity icons explained", 2026-04-15: https://techpp.com/2026/04/15/perplexity-icons-explained/ (secondary; the page refused the fetch, details from the search listing, checked 2026-11-07).
