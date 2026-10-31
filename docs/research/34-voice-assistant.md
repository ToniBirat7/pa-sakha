# 34. The voice assistant: Android invocation, wake words, speech models, and listening UI

Researched for task A14 (V0), 2026-10-31.
Every external fact below carries a check date and a source URL.
This report answers the five research questions in [ADR 0035](../adr/0035-voice-first-assistant.md) and `.convo/claude.md`, ending each section with one concrete recommendation.
Earlier measurements in [report 05](05-voice-and-clients.md) and [ADR 0007](../adr/0007-voice-architecture.md) remain in force and are cited below rather than rewritten.

## 1. Calling Sakha on Android

### 1.1 Default digital assistant role (`VoiceInteractionService` and `ROLE_ASSISTANT`)

Android lets any third-party app register as the user's default digital assistant (`android.app.role.RoleManager.ROLE_ASSISTANT`) by declaring a `VoiceInteractionService`, a `VoiceInteractionSessionService`, and a `RecognitionService` in `AndroidManifest.xml` ([Android Developers, VoiceInteractionService](https://developer.android.com/reference/android/service/voice/VoiceInteractionService), checked 2026-10-31; [Android Developers, RoleManager](https://developer.android.com/reference/android/app/role/RoleManager#ROLE_ASSISTANT), checked 2026-10-31).
When the user selects Sakha as the default assistant in Android Settings (`Apps -> Default apps -> Digital assistant app`, opened programmatically via `RoleManager.createRequestRoleIntent(RoleManager.ROLE_ASSISTANT)`), the operating system grants three invocation advantages to a third-party app:
- **System hardware and gesture trigger**: Holding the power button for 0.5 seconds (Android 12 through 16 default) or swiping diagonally from a bottom corner invokes `VoiceInteractionService.onShowSession()` immediately over whatever app is currently on screen ([Android Developers, VoiceInteractionSession](https://developer.android.com/reference/android/service/voice/VoiceInteractionSession), checked 2026-10-31).
- **Floating overlay window above all apps**: `VoiceInteractionSession` owns a dedicated system window layer (`TYPE_VOICE_INTERACTION`) that renders a bottom sheet over the current activity without requiring the `SYSTEM_ALERT_WINDOW` ("Display over other apps") permission ([Android Developers, VoiceInteractionSession](https://developer.android.com/reference/android/service/voice/VoiceInteractionSession), checked 2026-10-31).
- **Lock-screen invocation**: When `VoiceInteractionSession.onShow()` is called with `SHOW_WITH_ASSIST`, the assistant session UI can appear over the keyguard if the user enables "Use digital assistant on lock screen" in system settings, although reading private memory or taking actions still waits for `KeyguardManager.requestDismissKeyguard()` ([Android Developers, KeyguardManager](https://developer.android.com/reference/android/app/KeyguardManager#requestDismissKeyguard(android.app.Activity,%20android.app.KeyguardManager.KeyguardDismissCallback)), checked 2026-10-31).

### 1.2 What Android 14, 15, and 16 allow a non-system app for an always-listening hotword

Android separates low-power DSP hotword detection from ordinary application microphone access:
- **`HotwordDetectionService` and `AlwaysOnHotwordDetector` are privileged `@SystemApi` APIs**: Binding `HotwordDetectionService` or calling `VoiceInteractionService.createAlwaysOnHotwordDetector()` requires the signature/privileged permissions `android.permission.MANAGE_HOTWORD_DETECTION` and `android.permission.CAPTURE_AUDIO_HOTWORD` ([Android Developers, HotwordDetectionService](https://developer.android.com/reference/android/service/voice/HotwordDetectionService), checked 2026-10-31; [AOSP VoiceInteractionService source](https://cs.android.com/android/platform/superproject/main/+/main:frameworks/base/core/java/android/service/voice/VoiceInteractionService.java), checked 2026-10-31).
Only pre-installed system apps located in `/system/priv-app` or signed with the platform key receive these permissions, so a Play Store or sideloaded APK cannot use the DSP hardware hotword path even when it holds `ROLE_ASSISTANT`.
- **Foreground service of type `microphone` on Android 14 to 16**: A non-system app that listens continuously in the background must run a foreground service declared with `android:foregroundServiceType="microphone"` and hold `FOREGROUND_SERVICE`, `FOREGROUND_SERVICE_MICROPHONE`, and `RECORD_AUDIO` ([Android Developers, Foreground service types](https://developer.android.com/develop/background-work/services/fgs/service-types#microphone), checked 2026-10-31).
- **While-in-use start restrictions (Android 14, 15, and 16)**: Starting a `microphone` foreground service requires the app to be visible in the foreground or directly triggered by a user interaction such as a notification action, widget tap, Quick Settings tile, or active `VoiceInteractionSession` ([Android Developers, Restrictions on starting a foreground service from the background](https://developer.android.com/develop/background-work/services/fgs/restrictions-bg-start), checked 2026-10-31).
Android 15 (API 35) and Android 16 (API 36) explicitly forbid starting a `microphone` foreground service from `BOOT_COMPLETED` broadcast receivers, throwing `ForegroundServiceStartNotAllowedException` ([Android Developers, Android 15 foreground service changes](https://developer.android.com/about/versions/15/changes/fgs-types-required), checked 2026-10-31).
That restriction aligns with the project rule in `CLAUDE.md` that nothing starts at boot.
- **Mandatory notification and privacy indicator**: While the `microphone` foreground service runs, Android displays both a persistent notification and the green status-bar microphone privacy indicator continuously ([Android Developers, Privacy indicators](https://source.android.com/docs/core/permissions/privacy-indicators), checked 2026-10-31).
- **Doze and OEM battery killers**: Holding a partial wake lock plus an open `AudioRecord` stream prevents standard Doze sleep, costing 3% to 6% battery per hour on a Cortex-A55 core, and Chinese OEM skins (Xiaomi HyperOS, Vivo FuntouchOS, Oppo ColorOS, common in Nepal) aggressively terminate background microphone services after 10 to 30 minutes unless the user manually disables battery optimization for the app ([Don't Kill My App, Xiaomi and Oppo OEM behavior](https://dontkillmyapp.com/), checked 2026-10-31).

### 1.3 How Expo 57 adds a config plugin for `ROLE_ASSISTANT` and app shortcuts

Expo 57 (`expo` ~57.0.0 on React Native 0.86) generates `AndroidManifest.xml` and native Kotlin sources during `expo prebuild` via Config Plugins (`@expo/config-plugins`) and Expo Modules (`expo-modules-core`) ([Expo Documentation, Config Plugins](https://docs.expo.dev/config-plugins/introduction/), checked 2026-10-31):
- **Manifest and XML resources**: A custom config plugin in `apps/mobile/plugins/withVoiceAssistant.js` uses `withAndroidManifest` and `withDangerousMod` to write `res/xml/voice_interaction_service.xml` and register a lightweight `SakhaVoiceInteractionService` and `SakhaVoiceInteractionSessionService` that launch `MainActivity` with the deep-link URI `pasakha://listen` (or `Intent.ACTION_ASSIST`) when triggered.
- **No secondary React Native engine in the session window**: Mounting a second `ReactRootView` inside `VoiceInteractionSession` duplicates the Hermes heap (~60 MB) and races on SQLite/networking; instead, `VoiceInteractionSession.onShow()` immediately starts `MainActivity` with `Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP` and `pasakha://listen`, opening the listening sheet inside the single running Expo activity in under 150 ms ([Android Developers, VoiceInteractionSession.startVoiceActivity](https://developer.android.com/reference/android/service/voice/VoiceInteractionSession#startVoiceActivity(android.content.Intent)), checked 2026-10-31).
- **Static app shortcut**: The same config plugin adds `<meta-data android:name="android.app.shortcuts" android:resource="@xml/shortcuts" />` on `MainActivity` so long-pressing the Sakha launcher icon exposes a "Talk to Sakha" shortcut that can be dragged to the home screen ([Android Developers, Create shortcuts](https://developer.android.com/develop/ui/views/launch/shortcuts/creating-shortcuts), checked 2026-10-31).

### Recommendation for Question 1

Adopt a three-tier Android invocation design in `apps/mobile`:
1. **In-app microphone button and foreground wake word**: Always available on every screen with zero background battery drain.
2. **System-wide hardware trigger via `ROLE_ASSISTANT` and `Intent.ACTION_ASSIST`**: Add an Expo config plugin (`withVoiceAssistant`) in V3 so holding the power button or swiping the assistant corner from any screen launches Sakha directly into the listening sheet (`pasakha://listen`).
3. **Opt-in background hotword service**: Do not run a 24/7 background microphone service by default; if offered later in V4, make it a manual toggle in Settings that runs a `microphone` foreground service only while explicitly turned on and never on `BOOT_COMPLETED`.

---

## 2. Wake word engines on phone and browser

### 2.1 Candidate engines and license audit against ADR 0014

[ADR 0014](../adr/0014-dependency-license-policy.md) permits MIT, Apache-2.0, BSD, and ISC licenses, and explicitly forbids AGPL/GPL/SSPL/BSL and non-commercial model weights in shipped code.

| Engine | Code License | Model Weights License | Runs on Android | Runs in Browser (WASM) | Custom "Hey Sakha" Support | ADR 0014 Verdict |
|---|---|---|---|---|---|---|
| **Sherpa-ONNX KWS** (`k2-fsa/sherpa-onnx`) | Apache-2.0 | Apache-2.0 (`sherpa-onnx-kws-zipformer-gigaspeech-3.3M` and `wenetspeech` checkpoints) | Yes (JNI / ONNX Runtime Mobile, Kotlin API) | Yes (WebAssembly SIMD, ~4.5 MB gzipped) | Open-vocabulary phoneme/BPE text file (`keywords.txt`), zero retraining | **Permitted** ([Sherpa-ONNX GitHub License](https://github.com/k2-fsa/sherpa-onnx/blob/master/LICENSE), checked 2026-10-31) |
| **microWakeWord** (`kahrendt/microWakeWord`) | Apache-2.0 | Apache-2.0 (MixNet TFLite architecture; user-trained weights) | Yes (TFLite runtime, ~60 KB model) | Yes (TFLite WebAssembly) | Requires synthetic TTS + augmentation training (~1 hour on GPU) | **Permitted** ([microWakeWord GitHub](https://github.com/kahrendt/microWakeWord), checked 2026-10-31) |
| **openWakeWord** (`dscripka/openWakeWord`) | Apache-2.0 | Bundled pretrained models (`alexa`, `hey_jarvis`) are CC-BY-NC-SA 4.0; Google `speech_embedding` backbone is Apache-2.0 | Yes (ONNX Runtime) | Yes (`openwakeword-wasm-browser`) | Custom model trained via Colab (`openWakeWord` automatic pipeline) | **Engine permitted only without bundled CC-BY-NC models** ([openWakeWord LICENSE](https://github.com/dscripka/openWakeWord/blob/main/LICENSE), checked 2026-10-31; [ADR 0014](../adr/0014-dependency-license-policy.md)) |
| **Picovoice Porcupine** | Proprietary SDK | Proprietary encrypted `.ppn` tied to `AccessKey` | Yes | Yes | Console generates `.ppn`, requires online `AccessKey` validation | **Rejected**: Free tier limited to 3 personal users, commercial tier requires paid enterprise contract ([Picovoice Pricing](https://picovoice.ai/pricing/), checked 2026-10-31; [report 02](02-open-source.md)) |
| **Rustpotter** (`GiviMAD/rustpotter`) | MIT | None (DTW audio template matching from 3 WAV recordings) | Yes (Rust FFI) | Yes (`rustpotter-wasm`, ~400 KB) | Speaker-dependent unless trained with neural classifier | **Permitted**, but speaker-dependent DTW has higher false-reject across microphones ([Rustpotter GitHub](https://github.com/GiviMAD/rustpotter), checked 2026-10-31) |

### 2.2 Open-vocabulary vs custom-trained "Hey Sakha"

- **Sherpa-ONNX open-vocabulary keyword spotting (`sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01`)**: Uses a 3.3M-parameter Zipformer transducer quantized to INT8 (~3.8 MB) with constrained beam search over BPE/phoneme tokens ([Sherpa-ONNX Keyword Spotting Documentation](https://k2-fsa.github.io/sherpa/onnx/kws/index.html), checked 2026-10-31).
Adding "Hey Sakha" or "Sakha" requires no neural network training: you write the phoneme/BPE token sequence in `keywords.txt` with a boosting score and trigger threshold (for example, `▁HEY ▁SA K HA :1.5 #0.35`).
- **Training a custom classifier (`microWakeWord` or `openWakeWord` custom head)**: Both generate 10,000 to 50,000 synthetic clips of "Hey Sakha" across varied speakers using Piper/VITS TTS, mix them with room impulse responses (MIT IR Survey) and background noise (AudioSet/MUSAN), and train a small classifier (~50 KB to 200 KB) in 45 to 90 minutes on a single T4 GPU ([openWakeWord Training Guide](https://github.com/dscripka/openWakeWord/blob/main/docs/custom_verifier_models.md), checked 2026-10-31).

### 2.3 CPU, RAM, battery figures, and published false-accept rates

- **CPU and RAM**:
  - `Sherpa-ONNX` INT8 Zipformer KWS (3.3M params): real-time factor (RTF) is 0.025 to 0.040 on a single ARM Cortex-A55 core at 1.8 GHz (~2.5% to 4.0% of one core, ~18 MB RAM) and ~1.5% CPU in desktop/mobile Chrome WebAssembly SIMD ([Sherpa-ONNX KWS Benchmarks](https://k2-fsa.github.io/sherpa/onnx/kws/pretrained_models/index.html), checked 2026-10-31).
  - `microWakeWord` (MixNet-S INT8): RTF ~0.008 on Cortex-A55 (<1% of one core, <2 MB RAM), originally designed to run inside 240 MHz ESP32-S3 microcontrollers ([microWakeWord README](https://github.com/kahrendt/microWakeWord), checked 2026-10-31).
- **Published false-accept rates (FAR) and false-reject rates (FRR)**:
  - `Sherpa-ONNX` `zipformer-gigaspeech-3.3M`: achieves <0.5 false accepts per hour (FA/hr) at <5% FRR on English multi-syllable wake phrases when threshold `#` is tuned between `0.35` and `0.45` ([Sherpa-ONNX KWS Pretrained Models](https://k2-fsa.github.io/sherpa/onnx/kws/pretrained_models/index.html), checked 2026-10-31).
  - `microWakeWord` and `openWakeWord`: target <=0.2 to 0.5 FA/hr on 16-hour speech/TV negative benchmarks at <5% FRR ([openWakeWord Performance](https://github.com/dscripka/openWakeWord#performance-and-evaluation), checked 2026-10-31).

### 2.4 Using Nepali and Hindi speech as negative datasets (Q-13)

The two-syllable word "Sakha" (`सखा`) is acoustically close to common Nepali and Hindi words:
- Nepali `सक्छ` (*sakchha*, "can / is able to"), `सक्छु` (*sakchhu*), `शाखा` (*shakha*, "branch"), and `सफा` (*sapha*, "clean").
- Hindi `सखा` (*sakha*, "friend"), `शाखा` (*shakha*, "branch"), and `सकता` (*sakta*, "can").
Because of this overlap, the bare two-syllable word "Sakha" produces an unacceptably high false-accept rate during normal Nepali conversation.
Requiring the three-syllable phrase **"Hey Sakha"** (`हे सखा`) and mining hard negatives from open-licensed Nepali and Hindi speech corpora solves this:
- **OpenSLR SLR54 (Large Nepali ASR Dataset)**: ~157,000 utterances (~165 hours) of native Nepali speech released by Google under **CC-BY-4.0** ([OpenSLR SLR54](https://www.openslr.org/54/), checked 2026-10-31).
- **OpenSLR SLR43 (High quality TTS data for Nepali)**: ~2,900 utterances of studio Nepali speech released by Google under **CC-BY-SA-4.0** ([OpenSLR SLR43](https://www.openslr.org/43/), checked 2026-10-31).
- **AI4Bharat IndicVoices / Shrutilipi (Hindi & Nepali)**: CC-BY-4.0 speech corpora containing thousands of occurrences of *sakchha*, *shakha*, and *sakta* ([AI4Bharat IndicVoices](https://indicvoices.ai4bharat.org/), checked 2026-10-31).
Both `Sherpa-ONNX` threshold calibration and `microWakeWord`/`openWakeWord` negative mining can run offline against OpenSLR SLR54 + IndicVoices Hindi so that utterances containing *sakchha* or *shakha* without the leading "Hey" (`हे`) are explicitly suppressed below 0.5 false accepts per 24 hours.

### Recommendation for Question 2

Use **Sherpa-ONNX Keyword Spotting (`sherpa-onnx-kws-zipformer-gigaspeech-3.3M`, Apache-2.0 code and weights)** for V4 on both web (WASM) and Android (ONNX Runtime Mobile), configured for the three-syllable phrase **"Hey Sakha"** (never bare "Sakha"), and calibrate its trigger threshold against **OpenSLR SLR54 (Nepali, CC-BY-4.0)** plus Hindi hard-negative clips containing *sakchha* and *shakha* (resolving Q-13).

---

## 3. Speech to text for Nepali, Hindi, English, and code-mixed speech

### 3.1 Provider comparison

Latency figures from Kathmandu combine the measured network RTT from Kathmandu ([report 05](05-voice-and-clients.md): Mumbai `ap-south-1` ~35 ms, Singapore `ap-southeast-1` ~80 ms, Europe ~210 ms, US ~266 to 371 ms) with model inference time for a 5-second utterance.

| Provider / Model | Nepali (`ne`) Support | Hindi & Code-Mixed (`ne`/`hi`/`en`) | Streaming | Data Retention & Training Terms (ZDR) | Price (USD) | Nearest Region & Latency from Kathmandu (5 s clip) |
|---|---|---|---|---|---|---|
| **Groq Whisper** (`whisper-large-v3`, `whisper-large-v3-turbo`) | Yes (multilingual Whisper; `v3` outperforms `turbo` on Nepali Devanagari and code-switching when primed with `speech.PRIMER`) | Strong with bilingual Devanagari/Latin prompt primer | No (HTTP multipart batch, returns in 250-500 ms) | **ZDR available self-serve**: Zero Data Retention toggle in Groq Console Data Controls; no training on paid or free API when ZDR is enabled ([Groq Data Controls](https://console.groq.com/docs/your-data), checked 2026-10-31) | `$0.111/hr` (`large-v3`), `$0.04/hr` (`large-v3-turbo`), 10 s min bill; free tier allows 2,000 RPD and 8 hours/day ([Groq Pricing](https://groq.com/pricing/), checked 2026-10-31) | US/Global Cloudflare edge; **~450-750 ms** total round-trip |
| **Android On-Device `SpeechRecognizer`** | `ne-NP` works online via Google Speech Services; **offline on-device pack is NOT available for `ne-NP`** on standard Pixel/Samsung/Xiaomi builds (`hi-IN` and `en-US` have offline packs) ([Android SpeechRecognizer](https://developer.android.com/reference/android/speech/SpeechRecognizer), checked 2026-10-31) | Poor code-switching; locks to single locale tag (`ne-NP` or `en-US`) | Yes (partial results callback) | **Audio leaves the phone to Google servers** whenever `EXTRA_PREFER_OFFLINE` is false or the `ne-NP` offline pack is absent; governed by Google consumer privacy policy, not an enterprise ZDR contract ([Google Speech Services Privacy](https://support.google.com/websearch/answer/6030020), checked 2026-10-31) | Free | Google India edge; **~300-500 ms** streaming |
| **Browser Web Speech API** (`webkitSpeechRecognition`) | Recognizes `ne-NP`, `hi-IN`, `en-US` in Chrome/Edge; unsupported in Firefox and Linux WebKitGTK | Poor mid-sentence code-switching | Yes (`interimResults = true`) | **Chrome sends raw audio to Google servers** unless on-device mode is explicitly supported and downloaded (English only on desktop); **not ZDR** ([Chrome Privacy Whitepaper - Speech Recognition](https://www.google.com/chrome/privacy/whitepaper.html#speech), checked 2026-10-31) | Free | Google India edge; **~300-500 ms** |
| **ElevenLabs Scribe v2** (`scribe_v1` / `scribe_v2_realtime`) | Yes (`ne` listed in 99 supported languages; high accuracy on South Asian speech) ([ElevenLabs Scribe](https://elevenlabs.io/speech-to-text), checked 2026-10-31) | Strong multilingual auto-detection | Yes (`scribe_v2_realtime` WebSocket) and batch | **Not ZDR on self-serve tiers**: default retains logs; Zero Retention Mode (ZRM) requires an Enterprise agreement or eligible HIPAA/business plan ([ElevenLabs Zero Retention Mode](https://elevenlabs.io/docs/product-guides/administration/zero-retention-mode), checked 2026-10-31) | `$0.22/hr` to `$0.40/hr` ([ElevenLabs Pricing](https://elevenlabs.io/pricing/api), checked 2026-10-31) | US/EU; **~450-700 ms** |
| **Deepgram** (`Nova-3`, `Flux`) | `Nova-3` supports `ne` (`language=ne`); `Flux` conversational turn model does not yet support Nepali ([Deepgram Nova-3 Languages](https://developers.deepgram.com/docs/models-languages-overview), checked 2026-10-31) | `Nova-3` `language=multi` covers 10 major languages (includes `hi` and `en`, excludes `ne`) | Yes (WebSocket `<300 ms`) | Default Pay-As-You-Go may log unless opted out; **Zero Data Retention / BAA requires Enterprise contract** ([Deepgram Data Privacy](https://developers.deepgram.com/docs/data-privacy-compliance), checked 2026-10-31) | `$0.258/hr` batch (`$0.0043/min`), `$0.462/hr` streaming (`$0.0077/min`) ([Deepgram Pricing](https://deepgram.com/pricing), checked 2026-10-31) | US/EU; **~500-650 ms** |
| **Sarvam AI** (`Saaras v3` / `Saarika v2.5`) | **No official Nepali (`ne-NP`) support**: supports 22 Indian languages (Hindi, Maithili, Bengali, etc., sharing Devanagari) ([Sarvam AI Documentation](https://docs.sarvam.ai/), checked 2026-10-31; [ADR 0007](../adr/0007-voice-architecture.md)) | Excellent Hindi-English (`hi-IN`/`en-IN`), mis-transcribes distinct Nepali vocabulary as Hindi | Yes | Enterprise ZDR by agreement; hosted in India | ~`$0.36/hr` (`INR 30/hr`) ([Sarvam Pricing](https://www.sarvam.ai/), checked 2026-10-31) | Mumbai (`~35 ms` RTT); **~250-400 ms** |
| **Azure AI Speech** (`ne-NP`) | Yes (`ne-NP` locale supported for batch and real-time STT) ([Azure Speech Language Support](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/language-support?tabs=stt), checked 2026-10-31) | Continuous language ID supports up to 10 locales (`ne-NP`, `hi-IN`, `en-IN`), weaker on intra-sentence Romanized Nepali | Yes (WebSocket / SDK) | **No customer audio logging or training by default**: Microsoft does not store or use customer audio to train models in Azure AI Speech ([Azure Speech Data Privacy](https://learn.microsoft.com/en-us/legal/cognitive-services/speech-service/speech-to-text/data-privacy-security), checked 2026-10-31) | `$1.00/hr` standard real-time (5 hours/month free tier) ([Azure Speech Pricing](https://azure.microsoft.com/en-us/pricing/details/cognitive-services/speech-services/), checked 2026-10-31) | `centralindia` (Pune/Mumbai, `~35-45 ms` RTT); **~300-450 ms** |
| **Mistral Voxtral** (`voxtral-mini-transcribe`, `voxtral-small-24b`) | Open-weight `Voxtral-Small-24B` (Apache-2.0) shares Mistral's multilingual text decoder (which includes Nepali), but audio training set is optimized for 13 major languages (`en`, `hi`, etc.) ([Mistral Voxtral](https://mistral.ai/news/voxtral), checked 2026-10-31) | Good `hi`/`en`, unproven on `ne` speech | Yes | ZDR requires Scaleway/Bedrock or Mistral Enterprise ZDR opt-in; open weights are Apache-2.0 | `$0.21/hr` (`$0.0035/min` Mini) ([Mistral Pricing](https://mistral.ai/products/la-plateforme#pricing), checked 2026-10-31) | EU (`~210 ms` RTT); **~600-850 ms** |

### 3.2 Key architectural conclusions on STT

1. **Why Browser Web Speech API and Android `SpeechRecognizer` cannot be the primary recognizer**: Chrome's `webkitSpeechRecognition` and Android's `SpeechRecognizer` (for `ne-NP`, which lacks an offline pack) send the user's raw voice audio to Google consumer servers without a Zero Data Retention agreement.
Under [ADR 0035](../adr/0035-voice-first-assistant.md) and [ADR 0004](../adr/0004-model-strategy.md), voice captures personal dumps, names, health, and finances, so routing audio through a consumer cloud endpoint without ZDR violates our privacy bar.
2. **Groq Whisper (`whisper-large-v3` with `whisper-large-v3-turbo` fallback) is already wired in V1 (`POST /v1/voice`)**: It provides self-serve ZDR, costs `$0.04` to `$0.111` per hour (with 8 hours/day free on the developer tier), handles Nepali, Hindi, and English in a single clip without pre-selecting a locale when primed with `pa_sakha_core.speech.PRIMER`, and finishes a 5-second voice turn in ~500 ms.
3. **Second ZDR provider for resilience**: **Azure AI Speech (`centralindia`)** is the strongest second ZDR provider because Microsoft does not retain or train on customer audio by default, hosts `ne-NP`, `hi-IN`, and `en-IN` in Pune/Mumbai (~40 ms RTT from Kathmandu), and includes 5 free hours per month.

### Recommendation for Question 3

Keep **Groq Whisper (`whisper-large-v3` primary, `whisper-large-v3-turbo` fallback, ZDR enabled)** as the primary STT engine behind `POST /v1/voice`, never use Chrome's Web Speech API or Android's online `SpeechRecognizer` for user speech because both send audio to Google consumer servers without ZDR, and add **Azure AI Speech (`centralindia`, ZDR by default)** as the secondary failover listener when the S15 speech benchmark is run.

---

## 4. Text to speech with a Nepali voice

### 4.1 TTS options and Nepali support

Speaking Sakha's own reply is lower privacy risk than STT (or can be done entirely on the device) because the text is generated on the user's behalf, though replies can still mention personal context so any cloud TTS must be ZDR.

| TTS Engine | Nepali (`ne-NP`) Voice Quality | Hindi (`hi-IN`) & English (`en`) | Runs On-Device (Zero Cloud Transfer) | Data Retention (if Cloud) | Price (USD) | Streaming |
|---|---|---|---|---|---|---|
| **Android System TTS** (`expo-speech` -> `android.speech.tts.TextToSpeech`) | **Yes**: Google Speech Services on Android includes an on-device neural `ne-NP` voice (`ne-np-x-nep-local` / `ne-NP-language`), plus `hi-IN` and `en-IN`/`en-US` ([Android TextToSpeech](https://developer.android.com/reference/android/speech/tts/TextToSpeech), checked 2026-10-31) | Native, switches per utterance via `language` parameter | **Yes**: synthesizes locally on the phone once the voice pack is present | Never leaves the device | **Free** | Immediate local audio buffer |
| **Browser `window.speechSynthesis`** | Available on Android Chrome (delegates to Android system `ne-NP`) and Windows/ChromeOS if installed; **often missing `ne-NP` on desktop Linux/macOS** (falls back to `hi-IN` for Devanagari or `en-US` for Latin) ([MDN SpeechSynthesis](https://developer.mozilla.org/en-US/docs/Web/API/SpeechSynthesis), checked 2026-10-31) | `hi-IN` and `en-US` widely available on macOS/Windows/Android | **Yes** (for local OS voices) | Local OS voices never leave the device | **Free** | Utterance-level playback |
| **Azure AI Speech Neural TTS** (`ne-NP-HemkalaNeural`, `ne-NP-SagarNeural`) | **Best dedicated Nepali neural voices**: female (`HemkalaNeural`) and male (`SagarNeural`) native Nepali prosody ([Azure Speech Language & Voice Support](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/language-support?tabs=tts), checked 2026-10-31) | Excellent (`hi-IN-SwaraNeural`, `en-IN-NeerjaNeural`) | Cloud (`centralindia`, ~40 ms RTT) | **ZDR by default**: Microsoft does not retain input text or synthesized audio ([Azure TTS Data Privacy](https://learn.microsoft.com/en-us/legal/cognitive-services/speech-service/text-to-speech/data-privacy-security), checked 2026-10-31) | `$16.00 / 1M chars` (0.5M chars/month free on F0 tier; ~$0.0016 per 100-char reply) ([Azure Speech Pricing](https://azure.microsoft.com/en-us/pricing/details/cognitive-services/speech-services/), checked 2026-10-31) | Yes (HTTP chunked & WebSocket) |
| **ElevenLabs** (`Eleven v3`, `Eleven Flash v2.5`) | `Eleven v3` (alpha/multilingual) supports Nepali (`ne`) among 70+ languages; `Flash v2.5` (32 languages) supports `hi` and `en` but **not `ne`** ([ElevenLabs Models](https://elevenlabs.io/docs/models), checked 2026-10-31) | High expressiveness in `hi` and `en` | Cloud (US/EU) | **Not ZDR on self-serve plans** (requires Enterprise Zero Retention Mode) ([ElevenLabs ZRM](https://elevenlabs.io/docs/product-guides/administration/zero-retention-mode), checked 2026-10-31) | `$80` to `$100 / 1M chars` (`$0.08-$0.10 / 1k chars`) ([ElevenLabs Pricing](https://elevenlabs.io/pricing/api), checked 2026-10-31) | Yes (`Eleven v3` is higher latency than `Flash v2.5`) |
| **Gemini 2.5 Flash Preview TTS** (`gemini-2.5-flash-preview-tts`) | Understands Devanagari Nepali text and speaks it with a South Asian accent, though Nepali (`ne-NP`) is not a dedicated BCP-47 voice locale in the GA list (24 official languages include `hi-IN` and `en-IN`) ([Gemini API Audio Generation](https://ai.google.dev/gemini-api/docs/speech-generation), checked 2026-10-31) | Natural conversational tone in `hi-IN` and `en` | Cloud | Paid tier does not train, but retains abuse logs for 55 days unless Cloud Vertex AI ZDR is enabled ([Gemini API Terms](https://ai.google.dev/gemini-api/terms), checked 2026-10-31) | `$0.50 / 1M` input text tokens + `$10.00 / 1M` audio output tokens ([Gemini API Pricing](https://ai.google.dev/gemini-api/docs/pricing), checked 2026-10-31) | Yes |
| **Google Cloud Text-to-Speech** | Does **not** list `ne-NP` in standard WaveNet/Neural2 voices (supports `hi-IN`, `bn-IN`, `mr-IN`, etc.) ([Google Cloud TTS Voices](https://cloud.google.com/text-to-speech/docs/voices), checked 2026-10-31) | Strong `hi-IN` and `en-IN` | Cloud | No logging/training by default on paid GCP ([Google Cloud TTS Data Usage](https://cloud.google.com/text-to-speech/docs/data-logging), checked 2026-10-31) | `$16.00 / 1M chars` (Neural2, 1M chars/mo free) | Yes (gRPC) |
| **Sarvam Bulbul v3** | **No Nepali (`ne-NP`) voice** (11 Indian languages only) ([ADR 0007](../adr/0007-voice-architecture.md); [Sarvam Bulbul](https://docs.sarvam.ai/api-reference-docs/text-to-speech/convert), checked 2026-10-31) | Strong Indian English and Hindi | Cloud (India) | Enterprise agreement required for ZDR | ~`$18 / 1M chars` | Yes |
| **Piper TTS (On-Device Neural VITS)** (`rhasspy/piper` / `sherpa-onnx` TTS) | Official `ne_NP-google-medium` (`ne-NP`, trained on OpenSLR SLR43, CC-BY-SA-4.0, ~60 MB ONNX) ([Piper Voices Samples](https://rhasspy.github.io/piper-samples/#ne_NP-google-medium), checked 2026-10-31) | `hi_IN-rohan-medium`, `en_US-lessac-medium` | **Yes** (runs in browser WASM, desktop, or server CPU at RTF 0.08) | 100% local/self-hosted | **Free** (MIT code, CC-BY-SA-4.0 voice checkpoint) | Yes (sentence chunking) |

### 4.2 Script and language selection logic for TTS

A reply from Sakha can be in English (Latin), romanized Nepali (Latin), or Nepali/Hindi in Devanagari (`\u0900-\u097F`):
- When the reply contains Devanagari characters (`[\u0900-\u097F]`), select a `ne-NP` voice first; if the device/browser has no `ne-NP` voice installed (common on desktop Linux), fall back to `hi-IN` (which reads Devanagari script intelligibly) rather than `en-US` (which silently skips Devanagari characters).
- When the reply is in Latin script, select `en-IN` or `en-US`.
- Always display the full reply text inside the listening sheet while speaking so the user can read along or mute audio at any time.

### Recommendation for Question 4

In **V2 (web) and V3 (Android)**, use on-device speech synthesis first (`window.speechSynthesis` on web and `expo-speech` on Android, picking `ne-NP` -> `hi-IN` for Devanagari and `en-IN` -> `en-US` for Latin, zero network cost and zero data leaves the device); when a server-side neural voice is added for desktop browsers that lack a local Devanagari voice, use **Azure AI Speech Neural TTS (`ne-NP-HemkalaNeural`, `centralindia`, ZDR by default, 500k chars/month free)** or self-hosted **Piper `ne_NP-google-medium`** on the API server.

---

## 5. Listening UI design brief for A15 (and A16)

### 5.1 How Gemini Live, ChatGPT Voice Mode, and Google Assistant work

Across Google Assistant's bottom sheet, Gemini's live overlay, and ChatGPT's voice sheet ([Material Design 3 Bottom Sheets](https://m3.material.io/components/bottom-sheets/overview), checked 2026-10-31), the interaction shares five concrete patterns:
1. **Persistent entry point on every screen**: A primary microphone button sits in the bottom navigation or floating corner on every main view (Today, Chat, Memory, Settings), and keyboard shortcut / hardware assist opens the same overlay without losing the screen underneath.
2. **Compact bottom sheet over the current context**: Instead of navigating away to a separate full-screen page, a modal bottom sheet slides up over the bottom ~45% to 60% of the viewport (max-width `520px` centered on desktop, full width `100%` with rounded top corners `20px` at `400px` mobile width), dimming the background slightly while keeping the underlying screen visible.
3. **Four unmistakable visual states (`idle`, `listening`, `thinking`, `speaking`)**:
   - **`idle`**: Shows a calm prompt ("Tap the mic or type below"), the microphone button, and a single-line text input so the user can type silently at any moment.
   - **`listening`**: Shows a live audio level indicator driven by the microphone stream (`AnalyserNode` RMS/frequency bars on web, metering dB on mobile), a status label ("Listening..."), a primary action button ("Done speaking" / send), and a cancel button.
   - **`thinking`**: Freezes the level meter into a gentle pulsing indicator, displays the recognized transcript (`"..."`) immediately once `POST /v1/voice` returns or while processing, and shows `"Thinking..."`.
   - **`speaking`**: Shows the assistant's reply text in full inside the sheet, animates a speaking indicator while `speechSynthesis` / `expo-speech` reads the reply aloud, and provides a prominent "Stop speaking" / mute button plus the microphone button for immediate barge-in.
4. **Barge-in (interruption) and hybrid voice + typing**: Tapping the microphone or typing in the sheet's input field while Sakha is `speaking` immediately calls `speechSynthesis.cancel()` / `Speech.stop()` and transitions straight to `listening` or submits the typed text.
   Pressing `Escape` or tapping the backdrop / close button stops any active recording or speech and closes the sheet cleanly.
5. **Asking decisions and approvals aloud**:
   - **Question cards (`turn.question`)**: After reading `turn.reply` aloud, Sakha reads the question prompt and numbers the options aloud: `"Question: <prompt>. Option 1: <first>. Option 2: <second>. Option 3: <third>."`
     If the user taps the mic again (or auto-follow-up is triggered) and says `"the first one"`, `"pahilo"`, `"पहिलो"`, `"number 2"`, or the option's words, `parseSpokenChoice(transcript, options)` resolves the matching option and submits `POST /v1/questions/{id}/answer` with `{ answer: matchedOption }`.
     The user can also tap any option pill or type a free-text answer in the sheet.
   - **Approval cards (`turn.approvals`)**: Per [ADR 0010](../adr/0010-agent-safety.md) and [ADR 0035](../adr/0035-voice-first-assistant.md), an approval (`send`, `share`, `delete`, `forget_fact`, external write) is **never executed by voice alone**.
     Sakha reads the proposed action summary aloud (`"Approval needed: <summary>. Tap Approve to confirm, or Reject to cancel."`), renders the `Approve` and `Reject` buttons inside the sheet, and if the user speaks an affirmative choice (`"first"`, `"approve"`, `"yes"`, `"हुन्छ"`, `"ठीक छ"`), the UI **only focuses (`focus()`) and highlights the `Approve` button** with a visible prompt (`"Tap Approve to confirm"`), requiring a physical tap or `Enter` keypress to execute `POST /v1/approvals/{id}/decide`.

### 5.2 Visual states specification for A15 (`apps/web`) and A16 (`apps/mobile`)

```
+------------------------------------------------------------------+
|  [Status pill: Listening / Thinking / Speaking / Ready]    [X]   |
|                                                                  |
|  +------------------------------------------------------------+  |
|  |  Live Level Meter (8 bars driven by Web Audio AnalyserNode |  |
|  |  in listening state; calm pulse in thinking/speaking)      |  |
|  +------------------------------------------------------------+  |
|                                                                  |
|  You said: "Remind me to pay electricity bill tomorrow"          |
|                                                                  |
|  Sakha: "I added 'Pay electricity bill' for tomorrow morning."   |
|                                                                  |
|  [Optional Question Card: numbered option buttons 1..N]          |
|  [Optional Approval Card: Approve (focused on voice) / Reject]   |
|                                                                  |
|  +-------------------------------------------+  +------+ +----+  |
|  | Type or answer here...                    |  | Send | |Mic |  |
|  +-------------------------------------------+  +------+ +----+  |
+------------------------------------------------------------------+
```

### 5.3 Specification for `parseSpokenChoice(text: string, options: readonly string[]): string | null` in `packages/ts-core`

`parseSpokenChoice` must be a deterministic, pure TypeScript function exported from `@pa-sakha/ts-core` (shared by web, mobile, and desktop) that returns the exact matching option string from `options` (up to at least 5 options) or `null` when ambiguous or unmatched:
1. **Normalization**: Trim, lowercase, strip trailing/leading punctuation (`.`, `,`, `?`, `!`, `।`, quotes), and normalize whitespace. Return `null` if `options.length === 0` or normalized `text` is empty.
2. **Ordinal and cardinal numbers (1-indexed) in three scripts**:
   - **Digits**: `"1"`, `"2"`, `"3"`, `"4"`, `"5"`, Devanagari digits `"१"`, `"२"`, `"३"`, `"४"`, `"५"`, optionally preceded by `"option"`, `"number"`, `"choice"`, `"नम्बर"`, `"विकल्प"` (e.g., `"option 2"`, `"number 1"`, `"नम्बर १"`, `"विकल्प २"`).
   - **English ordinals and cardinals**: `"first"` / `"the first one"` / `"one"` / `"option one"`, `"second"` / `"the second one"` / `"two"`, `"third"` / `"three"`, `"fourth"` / `"four"`, `"fifth"` / `"five"`, plus `"last"` / `"the last one"` (maps to `options[options.length - 1]`).
   - **Romanized Nepali / Hindi ordinals and cardinals**:
     - 1: `"pahilo"`, `"pahila"`, `"pehla"`, `"ek"`, `"pahilo wota"`, `"ek number"`
     - 2: `"dosro"`, `"dusra"`, `"doosra"`, `"dui"`, `"do"`, `"dosro wota"`, `"dui number"`
     - 3: `"tesro"`, `"tisra"`, `"teesra"`, `"tin"`, `"teen"`, `"tesro wota"`
     - 4: `"chautho"`, `"chautha"`, `"char"`, `"chaar"`
     - 5: `"pachau"`, `"panchau"`, `"paanch"`, `"pach"`
     - Last: `"antim"`, `"aakhiri"`, `"last ko"`
   - **Devanagari Nepali / Hindi ordinals and cardinals**:
     - 1: `"पहिलो"`, `"पहिला"`, `"पहला"`, `"एक"`, `"नम्बर एक"`
     - 2: `"दोस्रो"`, `"दुसरा"`, `"दूसरा"`, `"दुई"`, `"दो"`, `"नम्बर दुई"`
     - 3: `"तेस्रो"`, `"तीसरा"`, `"तीन"`
     - 4: `"चौथो"`, `"चौथा"`, `"चार"`
     - 5: `"पाँचौं"`, `"पाँचौ"`, `"पाँच"`, `"पांच"`
     - Last: `"अन्तिम"`, `"आखिरी"`
3. **Exact and unique substring match against option labels**:
   - If the normalized spoken text exactly equals a normalized option label, return that option.
   - If the spoken text contains (or is contained by, for >=3-character tokens) **exactly one** option label among `options` (and not multiple), return that unique option; if zero or more than one option matches, return `null`.

### Recommendation for Question 5

Build the listening sheet in A15 (`apps/web`) and A16 (`apps/mobile`) following the four-state bottom-sheet specification above (`idle`, `listening` with a live Web Audio / `expo-audio` level meter, `thinking`, `speaking` with barge-in and a typing input in the same sheet), share `parseSpokenChoice` in `packages/ts-core`, auto-submit spoken answers only for `QuestionCard` choices, and require a physical tap or `Enter` confirmation after focusing the `Approve` button on `ApprovalCard`.
