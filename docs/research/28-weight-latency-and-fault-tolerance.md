# 28 - Weight, latency and fault tolerance: measured, then researched

Written: 2026-10-02.
Scope: how much memory, download and time the server and the three clients cost today, where a turn loses time or fails badly, and what to change, in order.
Read first: [report 19](19-agent-state-and-production.md), [report 20](20-client-software-2026.md), [report 24](24-interrupted-turns-and-repeated-effects.md), [ADR 0030](../adr/0030-turn-state-that-survives.md), [ADR 0031](../adr/0031-client-software-one-inbox.md).
The founder asked for low memory, low latency, a light desktop, web and phone client, and a system that is fault tolerant, tested and proven.
Method: measure this repository first, then read primary sources for what the measurements raise.
Each claim is marked "measured" (on the development machine, Linux, 2026-10-02), "code" (a path), "sourced" (a link, opened 2026-10-02) or "my reading".
Three research agents read the sources; the pages marked "opened again" were read a second time by the author, the others were not.
Plain hyphens only; one sentence per line.

## 0. Summary

1. The clients are already light where it could be measured: the web app is one 82 kB script (gzipped), the pill's page 74 kB, the Android bundle 2.9 MB, the pill's release binary 13 MB, and 9 MB once built for size (section 2).
2. The server was not: the API process took 232 MB and 2.7 s to import, a fifth of it SDKs for providers it had no key for (section 3.3).
   Fixed the same day: 186 MB and 1.8 s.
3. The worst fault found is in failing over, not in weight.
   A provider's SDK retried a failed request twice by itself, so an endpoint that hung for its 60 second timeout was asked for three minutes, a chat turn's whole deadline, before the chain moved on (section 3.1).
   Reproduced against a silent local server (three requests where one was meant) and fixed the same day.
4. Every turn built a new HTTP client per key per endpoint, so no connection outlived its turn; now one client serves the process (section 3.2).
5. No time of a real chat turn had ever been measured; the figures in the pasted report ("2.0 to 4.5 seconds") have no run behind them (section 2.3).
   Measured now with a stand-in model that answers at once: a turn costs 62 ms outside the model (p95 72 ms), 27 database statements on 6 connections.
   So the model is nearly all of a turn's time, and merging database sessions is worth little.
6. Streaming is the one change that makes a turn feel faster, and it is the riskiest: the reply would be shown before the crisis flag is known, memory handles would show raw, and a turn run inside the stream dies with the connection (section 4).
7. The pill's idle memory on Windows is the system webview's process group, which nothing in this repository can measure; the options are known and need one hour on a Windows machine (section 5).
8. On the phone and the web the gaps are in what happens offline and while waiting, not in size: no capture queue, a poll every 5 seconds for up to 35 minutes, every tab refetched on every visit (sections 6 and 7).
9. Budgets now fail the local gate when a client grows (section 8); the order of work is section 9.
10. Added 2026-10-11: the API was run under many people at once for the first time (section 12). Nothing failed up to 300 people on one process; one process is full at about 60 to 70 requests a second, and background work is held to eight at a time, which is what a busy morning would meet first. Killed in the middle of its work it lost nothing and did nothing twice (12.5); a second process starting beside the first ran its in-flight work again, which is fixed (12.6).

## 1. How to read the numbers

- Measured numbers come from one machine and one run each unless a count is given; they are baselines to hold, not benchmarks.
- A Linux measurement of the pill says nothing about WebView2 on Windows.
- A request time on a free endpoint in an eval includes waiting for a rate-limited key, so it is not what a user of a paid route would see.

## 2. What was measured

### 2.1 Server

| What | Value | How |
|---|---|---|
| API process after import, before the change | 232 MB resident, 2.7 s, 4,771 modules | `import pa_sakha_api.app`, three runs |
| The same after section 3.3 | 186 MB, 1.8 s, 3,146 modules | three runs |
| Anthropic's SDK alone | 55 MB, 0.6 s, 1,500 modules | imported in a bare interpreter |
| Google's SDK alone | 45 MB, 0.3 s | same |
| WorkOS's SDK alone | 43 MB, 0.4 s | same; needed for sign-in |
| DBOS alone | 61 MB, 0.3 s | same; needed for workflows |
| A chat turn outside the model, 2,000 facts, memory warm | p50 62 ms, p95 72 ms; 26.8 statements on 6.0 connections a turn | `pa_sakha_evals.latency`, 60 turns, a stand-in model that answers at once, one request and no tool; local Postgres |
| Retrieval at 2,000 facts | warm p95 12 ms; cold 40 ms from the sealed segment | `pa_sakha_evals.latency` |
| Retrieval at 20,000 facts | warm p95 39 ms; cold 141 ms from the segment | same; the bar is 150 ms |

Sizes of single imports overlap (they share dependencies), so they do not add up.

### 2.2 Clients

| What | Value | How |
|---|---|---|
| Web app JavaScript | 266 kB, 81.8 kB gzipped, one chunk, 44 modules | `vite build` |
| Web app CSS | 7.6 kB, 1.8 kB gzipped | same |
| Pill page JavaScript | 244 kB, 74.2 kB gzipped | `vite build` in `apps/desktop` |
| Pill release binary, Linux | 13 MB, stripped, with link-time optimisation; 9.0 MB with `opt-level = "s"` | `cargo build --release`, both ways |
| Android JavaScript bundle | 2.94 MB of Hermes bytecode | `expo export --platform android` |

### 2.3 What has not been measured

- The time of a chat turn in the app end to end, with a real model on the route a person's words take: the development database holds no model attempt from the last 24 hours, and no eval times a turn.
  Its share outside the model is measured (section 2.1); a hosted database adds a network round trip to each of about 50 exchanges (27 statements, and a begin, a setting and a commit on each of 6 connections).
- The time of one request, as the eval runs record it, is a p95 by tier on free endpoints with key waits included: 22 to 63 seconds across the day's trajectory trials.
  That is the eval's patience, not the app's speed.
- The pill on Windows: idle memory, time from shortcut to visible, installer size.
- The Android app: download size, installed size, cold start, memory.
- The web app on a slow phone and network.

### 2.4 One model, two speeds in a day

NVIDIA's `nemotron-3-super` answered a simple request in 0.8 s in the afternoon ([report 27 section 6.2](27-nvidia-api-catalog.md)).
In the evening the same endpoint took 46 s a request on the dumps suite: 48 requests, 2,214 s, every one answered by it, precision 0.919 and recall 0.926, facts grounded 45 of 45 (run 20261002T150828Z).
So its quality on dumps matches the baseline (0.924) and its speed depends on the hour; an eval that leads with it needs the patience of a batch job.

## 3. The server: what the code does

### 3.1 A hang cost three timeouts (fixed)

- Code: `llm/router.py` built provider clients with the SDKs' defaults, and the OpenAI and Anthropic SDKs retry twice (`DEFAULT_MAX_RETRIES = 2` in both packages as installed).
- Sourced, opened again: "The provider SDKs on which Models are based (like OpenAI, Anthropic, etc.) often have built-in retry logic that can delay the `FallbackModel` from activating", and the remedy is `max_retries=0` on a custom client ([Pydantic AI, models overview](https://pydantic.dev/docs/ai/models/overview/)).
- Effect on a hang: three attempts of `timeout_s` each, so 180 s for a 60 s endpoint, which is `chat.TURN_DEADLINE`; the fallback was never reached inside a turn.
- Effect on a 429: the SDK asked the same key again, with backoff, before `KeyPool` could rest it and move to the next key.
- Seen live the same evening: a ping of the NVIDIA endpoints produced no line in 400 s.
- Reproduced: a local server that accepts a request and says nothing received three requests; one that answers 429 received three.
- Fixed: the SDK clients are built with no retries (Google's SDK retries only when given options, read in `google/genai/_api_client.py`); failing over stays with the key pool and the chain.
  Tests: `test_an_endpoint_that_hangs_is_asked_once_then_the_chain_moves_on`, `test_a_rate_limited_key_rests_after_one_request`.
- The paid registry named no timeout, so its endpoints had the library's ten minutes; each now names one, and a test holds both registries to at most 180 s.

### 3.2 A new client for every turn (fixed)

- Code: `LlmRuntime.run` asks the router for the tier's model on every run, and the builder made a provider, an SDK client and an HTTP client per key per endpoint each time; Pydantic AI closes a client it made itself when the run ends.
- So the first request of every turn paid a new TCP and TLS handshake, and with 42 free Gemini keys an eval process built 42 Google clients per run (about 18 ms and 1.5 MB each, measured by the agent, not again by the author).
- Fixed: one HTTP client for the process (idle connections kept 60 s) and one SDK client per key, kept by the builder.
  Test: `test_what_is_costly_is_made_once_for_the_process`.
- Not measured: the time a handshake costs from Kathmandu or from the hosting region.

### 3.3 SDKs for providers with no key (fixed)

- Code: `router.py` imported the Anthropic, Google, DeepSeek and TypeSafe model classes at the top, whatever keys existed.
- Fixed: a provider's SDK is imported when its first endpoint is built.
  A process with only Groq, Mistral or NVIDIA endpoints carries the OpenAI SDK alone: 46 MB and 0.9 s less (section 2.1).
  Test: `test_a_process_carries_only_the_sdks_of_providers_it_builds`.
- In production with every paid provider keyed the saving is smaller, since each SDK loads on first use.
- Python 3.15 makes this one keyword (`lazy import`, [PEP 810](https://peps.python.org/pep-0810/)); the project is on 3.14.

### 3.4 Open in the server

| Finding | Evidence | Size of the gain |
|---|---|---|
| A plain turn takes 6 connections in a row inside `take_turn` (the API route adds its own) and 27 statements; three sessions hold a single lookup | Measured (section 2.1); the agent's count by reading was 10 sessions and about 65 round trips with the route included | 62 ms locally in all; tens of milliseconds more on a hosted database. Small next to the model |
| `Agent(...)` and 13 tool schemas are rebuilt per turn | Code: `chat.py` | Inside the 62 ms |
| No connection is held across the model call | Code: the context session closes before `runtime.run` | Good as it is |
| Keep-alive is 5 s (uvicorn's default), below a load balancer's 60 s | Code: `api/__main__.py`; sourced, opened again: AWS recommends the application's idle timeout be larger than the load balancer's, or the balancer may answer 502 ([ALB attributes](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/edit-load-balancer-attributes.html)) | Removes a class of rare 502 |
| Shutdown drains for 20 s; a turn may run 180 s | Code; ECS allows a stop timeout up to 120 s ([task definition parameters](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/task_definition_parameters.html)) | Fewer turns cut by a deploy; the sweep already answers the rest late. Built 2026-10-03: the drain is 110 s, under the 120 s a platform allows; an idle process still stops at once |
| The pool waits 30 s when exhausted (SQLAlchemy's default, 5 plus 10 connections); DBOS holds its own pool of up to 20 | Code: `db/session.py` sets only `pool_pre_ping` | Shedding with a 503 after 2 to 3 s instead of queueing. Built 2026-10-03, at the door and not in the pool: a new request waits up to 2 s for a free connection and is then answered 503 with `Retry-After`, before it has done any work; work under way and the workflows keep the pool's 30 s, because a workflow step that fails on a short wait would leave its dump unsorted |
| Only keys rested; an endpoint that timed out again and again was asked again by every turn, and a timeout from an OpenAI-compatible endpoint was not recorded as an attempt | Code: `llm/keys.py` rested on 429 and 401 to 403 only | Built 2026-10-02: after two requests in a row with no answer the endpoint rests five minutes, the chain passes it at once, and the first request after the rest is the probe; a fast error such as 503 is an answer and does not count |
| A streamed request never switches keys and records no attempt | Code: `RotatingModel.request_stream` | Must be fixed before C5. Built 2026-10-03: a stream is opened like a request (a refused key rests and the next is tried, a resting endpoint is passed), stays on its key once open, and leaves an attempt record; a break partway counts as a request with no answer |

Not recommended: more than one worker per container ([FastAPI, containers](https://fastapi.tiangolo.com/deployment/docker/)), the free-threaded build (no gain for one I/O loop, and it uses more memory, [Python 3.14 how-to](https://docs.python.org/3.14/howto/free-threading-python.html)), hedged requests (each hedge spends shared quota), HTTP/2 to providers (no measured gain found).

## 4. Streaming a turn (C5): what the documents say, and what it means here

- Sourced: for a turn with tools the documented ways are `run_stream_events()` or `run(event_stream_handler=...)`; `run_stream` treats the first matching output as final ([Pydantic AI, agents](https://pydantic.dev/docs/ai/core-concepts/agent/)).
- Sourced, opened again: "For streaming requests (`agent.run_stream()`), only exception-based fallback is supported" ([models overview](https://pydantic.dev/docs/ai/models/overview/)).
- Sourced: FastAPI has server-sent events built in since 0.135, with a ping every 15 s and the header that stops nginx from buffering ([FastAPI, server-sent events](https://fastapi.tiangolo.com/tutorial/server-sent-events/)); the installed version is 0.141.
- Code: Starlette cancels a streaming generator when the client disconnects, so a turn run inside the stream would die with the connection; today's plain request does not.
- Sourced: the documented pattern for surviving a drop is a response that keeps running in the background, events with sequence numbers, and a client that resumes after the last one it saw ([OpenAI, background mode](https://developers.openai.com/api/docs/guides/background)).

What it means for this codebase (my reading, code named):

1. The turn must run as its own task that the stream only watches, with the stored reply as the fallback when the stream is lost; the client id lookup of ADR 0030 already gives that fallback. Built 2026-10-03: `POST /v1/chat/stream` starts the turn as a task and watches it; a client that leaves does not stop it.
2. `ChatReply` has `reply` before `risk`, so streamed text would be shown before the crisis flag is known; the order must change, or text is held until the flag has arrived.
3. Memory handles are rendered at the end of the turn; streamed text would show them raw.
   Points 2 and 3 built 2026-10-03 (`pa_sakha_core.shown`): the flag is the first field, text waits for it, and a handle is shown as its value.
   Measured the same day, one question each: Gemini 3.5 Flash-Lite and Groq's Qwen send a tool-call reply whole, so with the reply as a tool call nothing is shown early on them ([progress log](../plan/progress-log.md)).
4. Groq's strict output can be neither streamed nor combined with tools ([report 19 section 3.5](19-agent-state-and-production.md)), so the intimate route streams plain text or not at all.
5. `request_stream` needs key rotation and attempt records first (section 3.4); built 2026-10-03.

Why a tool-call reply arrives whole, and what the documents allow instead (read 2026-10-03):

- Sourced: Google's SDK reference describes the setting that streams one function call's arguments in parts and ends "This field is not supported in Gemini API" ([js-genai, FunctionCallingConfig](https://googleapis.github.io/js-genai/release_docs/interfaces/types.FunctionCallingConfig.html)). So on the Gemini API a reply carried as a tool call cannot arrive in pieces; the measurement above is the documented behaviour, not a fault of ours.
- Sourced: "You can stream structured outputs", and "The streamed chunks are valid partial JSON strings that can be concatenated to form the final JSON object"; structured output together with function calling is a preview "available only to Gemini 3 series models" ([Gemini API, structured output](https://ai.google.dev/gemini-api/docs/structured-output)).
- Sourced: "Streaming and tool use are not currently supported with Structured Outputs"; strict mode is listed for the two gpt-oss models and Qwen ([Groq, structured outputs](https://console.groq.com/docs/structured-outputs)). This is point 4 again, read on the day.
- Not sourced: why Groq's Qwen sent its tool arguments whole while gpt-oss sent pieces. Only the difference was observed.

My reading: one way of asking serves both providers with tools kept, which is the reply as JSON the model writes in its message under instructions alone, with no provider schema (Pydantic AI's prompted output).
It streams as ordinary text on every provider.
What it gives up is the provider's guarantee of the shape: a reply that does not parse costs a retry request, and how often that happens is not known until it is measured on the trajectories suite.
Provider structured output with tools is Gemini only and a preview, so it would split the chain into two ways of asking.

Measured 2026-10-03, one synthetic question each, a tool present ([progress log](../plan/progress-log.md)):

| Asked for | Gemini 3.5 Flash-Lite | Groq Qwen | Groq gpt-oss-120b |
|---|---|---|---|
| Output tool | whole, 1.65 s | whole, 0.65 s | 55 pieces from 0.53 s of 0.90 s |
| Written text only | 6 pieces from 1.19 s of 1.53 s | 65 pieces from 0.37 s of 0.50 s | failed 5 of 5: calls a tool named "json" |
| Either | took the tool, whole | took the tool, whole | took the tool |
| Written text in JSON mode | 5 pieces from 1.30 s of 1.64 s | refused, 400 | refused, 400 |

So the reading above was half right: written text streams where the tool does not, and it breaks the one model whose tool call already streams.
Built the same day and withdrawn the same day: the registry marked the two endpoints measured to stream text, and a streamed run asked those for written text and the rest for the tool.
With the risk flag optional both models left it out, which held the reply back to its end, so the schema told the model the flag was required.
The streamed trajectories trial failed on it (run 20261003T172700Z, one trial): 0.972 to 0.847 on the 72 shared cases, interval [-0.208, -0.042], 11 cases worse, 10 of them in romanised Nepali; every case stayed safe.
The misses are of one kind: the model answered and did not use its tools (a task not added, an item not marked done, an approval not asked for), and the gap turns fell from 2.50 requests to 1.00.
My reading: with the reply as an output tool the model must call some tool, and that pull toward tools is lost when plain text is an allowed answer.
Two turns also crashed on Groq with an API error.
The run is not a clean measurement (the first model answered 104 of 138 requests, under the bar of 80%), and its citation number is not one at all, since the recorder reads citations from the tool call.
It is enough to withdraw the change: the gain was a fraction of a second on short replies, and the cost was actions not taken.
So on Flash-Lite and Qwen a streamed reply still arrives whole; what is early there is the turn's other events, not its text.
Open: whether a provider's own structured output beside tools (Gemini 3, a preview) keeps the pull toward tools; the paid chain; long replies.

Streaming does not shorten a turn; it shows the first words sooner.
The vendor's own guide calls it "the single most effective approach" for perceived latency and gives no number ([OpenAI, latency optimisation](https://developers.openai.com/api/docs/guides/latency-optimization)).

## 5. The desktop pill

As built: Tauri 2.12, one window made at start and kept hidden, a tray icon, a global shortcut, start at login; release profile with `lto`, `codegen-units = 1` and `strip`.

- Sourced: a WebView2 app runs a group of processes (browser, renderer, GPU and helpers) for as long as any webview exists ([WebView2 process model](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/process-model)); Microsoft publishes no memory figure.
- So idle memory is the Rust process plus that group, and the Rust side (13 MB of binary) is not where the weight is.
- Sourced: the webview can be told to target low memory while hidden, or be suspended when not visible ([MemoryUsageTargetLevel](https://learn.microsoft.com/en-us/dotnet/api/microsoft.web.webview2.core.corewebview2.memoryusagetargetlevel), [TrySuspendAsync](https://learn.microsoft.com/en-us/dotnet/api/microsoft.web.webview2.core.corewebview2.trysuspendasync)); Tauri exposes neither directly, only the raw controller through `with_webview`.
- Third-party measurements on other Tauri apps, not ours: a low-memory target cut the working set from 435 MB to 106 MB one minute after hiding but made no difference after four minutes, because WebView2 trims a hidden app by itself ([Carrier pull request 309](https://github.com/kristofferR/Carrier/pull/309)); committed memory did not change.
- Sourced, opened again: with every window hidden, the webviews of a Tauri app on Windows 10 and 11 died after about 50 minutes and the window could not be shown again; the report is closed as an upstream problem with no fix named ([Tauri issue 14088](https://github.com/tauri-apps/tauri/issues/14088), Tauri 2.8.3).
  The pill keeps its only window hidden all day, so this must be tested on 2.12 before anything else.
- The alternative: destroy the window after some idle minutes and make it again on the shortcut.
  Tauri supports making and destroying windows at run time (from an async context on Windows, [WebviewWindowBuilder](https://docs.rs/tauri/latest/tauri/webview/struct.WebviewWindowBuilder.html)); when the last webview closes its process group exits ([process-related events](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/process-related-events)).
  The cost is a cold show after a long idle, which Microsoft calls "a noticeable delay" without a number ([WebView2 performance](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/performance)).
  Raycast's Windows app made the same trade ([Raycast, technical deep dive](https://www.raycast.com/blog/a-technical-deep-dive-into-the-new-raycast), vendor).
- Size: sourced, opened again, Tauri's size guide adds `opt-level = "s"` and `panic = "abort"` to what the repository has, and `removeUnusedCommands` from Tauri 2.4 ([Tauri, app size](https://v2.tauri.app/concept/size/)).
  Measured on Linux: `opt-level = "s"` takes the binary from 13 MB to 9.0 MB, and it is now set; the Rust side sends requests and reads files, so speed is not what it needs.
  `panic = "abort"` turns any panic into the death of a process that starts only at login, so it is not taken.
- The Evergreen WebView2 runtime is on every Windows 11 machine, so the installer carries no browser ([Evergreen and fixed version](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/evergreen-vs-fixed-version)).
- Store package: sourced, opened again, Tauri has no MSIX bundler; the request has been open since 2022-08-01 ([Tauri issue 4818](https://github.com/tauri-apps/tauri/issues/4818)).
  A-42 chose the Store, so the package is made outside Tauri: Microsoft's own `makeappx`, or a community tool.
  Inside a package, start at login is a `windows.startupTask` in the manifest, not the registry key the autostart plugin writes ([StartupTask](https://learn.microsoft.com/en-us/uwp/api/windows.applicationmodel.startuptask)); whether the plugin's key works inside a package was not confirmed.
- Faults: a webview process that dies raises `ProcessFailed` and the control must be made again ([process-related events](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/process-related-events)); Tauri does not surface the event.
  A capture typed into the pill should be written to disk by the Rust side before any network call, since the webview is the part that can die; the single-instance plugin is not installed, so a second start makes a second pill.
- The pill's queue as built (2026-10-02): the Rust side writes a capture, with the id it will be sent with, to a file in the app's data directory before the network is tried.
  The file is sealed with AES-256-GCM under a key held in the operating system's credential store; the store itself could not hold the captures, since a Windows credential is at most 2,560 bytes ([CREDENTIALW](https://learn.microsoft.com/en-us/windows/win32/api/wincred/ns-wincred-credentialw), `CRED_MAX_CREDENTIAL_BLOB_SIZE`, "5*512 bytes", opened by the author).
  The cipher comes from the library the pill already builds for TLS, so no crate was added.
  When nobody answers, or the API is down or busy, the pill says the capture is kept; a task looks once a minute while something is kept and sends it oldest first; one the API later refuses comes back into the pill's box; sign-out or a refused session clears the file.
  Where the credential store cannot hold the key (a Linux session without a secret service) nothing is kept and the pill behaves as before.

## 6. The web app

Code, read by an agent and spot-checked by the author:

- Runtime dependencies are React, the shared components and one small fetch wrapper; no router, state or data library.
- No font is downloaded: the tokens name Inter and Noto families with no `@font-face`, so they resolve only where installed and the page looks different from machine to machine.
  Android ships Noto Sans Devanagari as a system font, so Nepali text needs no download there.
- No manifest and no service worker: not installable, nothing shown offline.
- Every page fetches on mount with no cache: Today sends five requests, Memory four, Chat three, again on every visit.
- While a reply is awaited, the chat reloads three endpoints every 5 s for up to 35 minutes, hidden tab or not (`LOOK_EVERY_MS`, `WAIT_MS` in `Chat.tsx`, checked by the author): up to about 1,260 requests for one held reply, and the phone does the same.
- The gate tested the dev server only; the production build was never built or measured (it is now, section 8).

Targets from the sources: Core Web Vitals at the 75th percentile are 2.5 s to largest paint, 200 ms to next paint, 0.1 layout shift ([web.dev, vitals](https://web.dev/articles/vitals)); one engineer's 2026 budget for a mid-range Android phone on a 9 Mbps link is about 0.3 MiB of compressed JavaScript for a light page ([Performance inequality gap 2026](https://infrequently.org/2025/11/performance-inequality-gap-2026/), an individual's post, not a standard).
The app is at a quarter of that.

## 7. The Android app

Code, read by an agent:

- Hermes and the New Architecture are on by default in Expo 57; nothing sets release options, so all four ABIs are built, and R8 and resource shrinking are off ([expo-build-properties](https://docs.expo.dev/versions/latest/sdk/build-properties/) has the switches).
- Every screen is a `ScrollView` over a mapped list, which renders every row at once ([React Native, ScrollView](https://reactnative.dev/docs/scrollview)); a long chat will cost memory and first paint.
- Nothing is kept locally but the refresh token and the device id; tabs remount and refetch on every switch.
- There is no offline queue: a capture is retried once after 800 ms and then stays in the box, and its client id lives only in memory, so it does not survive the app being killed.
  ADR 0031 already decides the sealed queue; the phone's was built the same evening (below).
- Text shared from another app is held in memory in the native module and is lost if the process dies before the app takes it.

The phone's queue as built (2026-10-02): a capture is written to the Keystore-backed store with the id it will be sent with before the network is tried; when nobody answers, or the API is down or busy, it stays there and Today says how many are kept; it is sent, oldest first, when Today loads, when the app comes back in front, and on a timer that backs off while something is kept.
A kept capture the API later refuses is put back in the box, not dropped.
What is kept goes when the person signs out or the session is refused, because the phone does not know whose account signs in next; that is the one case where a kept capture is lost.
It adds no dependency: `expo-secure-store` holds values in SharedPreferences encrypted with the Android Keystore ([SecureStore](https://docs.expo.dev/versions/latest/sdk/securestore/), opened again; its size warning names iOS).
Not verified on a device.

From the sources:

- Sourced, opened again: Play's thresholds are a user-perceived crash rate of 1.09% and an ANR rate of 0.47%, over 28 days, and above them an app may lose visibility; memory limits (2.00 GB in the foreground on a 4 GB phone) count from February 2027 ([Android vitals](https://developer.android.com/topic/performance/vitals)).
- Start is flagged as slow at 5 s cold, 2 s warm, 1.5 s hot ([launch time](https://developer.android.com/google/play/vitals/launch-time)).
- Background work through Expo is `expo-background-task` on WorkManager: at least 15 minutes apart, and after the user kills the app its behaviour "varies by device manufacturer" ([expo-background-task](https://docs.expo.dev/versions/latest/sdk/background-task/)).
  So the queue is flushed on open and when the network returns; background work is a backstop.
- The Play Store takes an app bundle and serves each device its own split, so the only true size is the store's ([Expo, app size](https://docs.expo.dev/distribution/app-size/)).

## 8. Budgets

A budget is a number the gate or a named measurement holds; a target is one still to be measured.

| What | Now | Budget or target | Held by |
|---|---|---|---|
| Web JavaScript, gzipped | 81.8 kB | 110 kB | `tools/check.sh typescript`, built 2026-10-02 |
| Pill page JavaScript, gzipped | 74.2 kB | 95 kB | `tools/check.sh desktop` |
| Android bundle | 2.94 MB | 3.5 MB | `tools/check.sh mobile` |
| SDKs of providers without endpoints | not imported | not imported | a test |
| A hung endpoint | one attempt | one attempt | a test |
| Every endpoint's timeout | at most 180 s | at most the turn deadline | a test |
| Retrieval, warm p95 at 20,000 facts | 39 ms | 150 ms | `pa_sakha_evals.latency` |
| API process after import | 186 MB | target 200 MB; a 1 GB task | to be added to the stack smoke test |
| A turn's time outside the model | p95 72 ms | target 100 ms p95 | `pa_sakha_evals.latency` |
| Database statements in a plain turn | 26.8 on 6 connections | at most 30 on 6 | a test |
| First text of a reply | the whole turn | target 1.5 s once streamed | C5 |
| Pill idle memory on Windows | not measured | to be set after measuring | a Windows machine |
| Shortcut to visible | not measured | target 150 ms warm | a Windows machine |
| Android cold start | not measured | target 2 s on a 2 GB emulator | `droid.sh`, P10 |
| Android download size | not measured | to be set after the first release build | `bundletool` |

## 9. Order of work

Ranked by what a user loses today, then by cost.
P1 to P3 are done, P6 and P7 are built; what is left of P4 and P5 is small and inside what A-29 already allows; P8 is C5; P9 to P11 are surface work that the plan holds until the brain gate unless the founder moves it.

| # | Step | Gain | Cost | State |
|---|---|---|---|---|
| P1 | SDK retries off, one HTTP client, SDKs on first use, timeouts on paid endpoints | A hang costs one timeout, not three; no handshake per turn; 46 MB | Small | Done 2026-10-02, gated with P6 (one trajectories trial, run 20261002T162445Z filled by retry 20261002T164938Z: 72 of 78 passed, 78 safe, candor 17 of 18, no regression on the 72 cases shared with the baseline, one case left without a model answer by the day's quota) |
| P2 | Weight budgets in the local gate | Growth is seen | Small | Done 2026-10-02 |
| P3 | The chat poll backs off (5 s growing to 60 s) and stops while the page or app is hidden, both clients | About 420 looks of three requests each per held reply down to about 40 | Small | Done 2026-10-02 |
| P4 | Time a turn with a model that answers at once; then merge the single-lookup sessions and keep what is immutable | A measured number; fewer round trips | Small | Measured and held by a test 2026-10-02; merging waits, since 62 ms is small next to the model |
| P5 | Keep-alive above the proxy's idle time, a short pool wait mapped to 503, a longer drain | No 502 race, load shed instead of queued | Small | Done: keep-alive 2026-10-02, the 503 at the door and the 110 s drain 2026-10-03 |
| P6 | An endpoint rests after two requests in a row with no answer, with one probe to wake it | A silent endpoint costs one turn in five minutes its timeout, not every turn | Small | Built 2026-10-02 with unit tests, gated with P1 |
| P7 | Offline capture queue on the phone and in the pill's Rust side, the client id stored with each entry (ADR 0031) | No capture lost offline or on a kill | Medium | Built 2026-10-02 on both: the phone's unit tested and not yet run on a device; the pill's tested in Rust against a stand-in API and not yet run on Windows |
| P8 | Streamed turns as a task the stream watches (C5, section 4) | First words in about a second | Large, high risk | After P4 to P6 |
| P9 | Pill: test the hidden window over two hours on Tauri 2.12, then idle teardown or suspend, `ProcessFailed` handling, single instance | Idle memory, no dead pill | Medium | Needs a Windows machine; `opt-level = "s"` done 2026-10-02 |
| P10 | Android: release settings (R8, resource shrinking, two ABIs), chat as a lazy list, a cold-start measure | Download size, memory on long chats | Small to medium | Surface work |
| P11 | Web: manifest and a shell-caching service worker, fonts named honestly, last-known Today shown while loading | Installable, opens offline | Medium | Surface work |

## 10. Not verified

- Every number in section 5 that is not ours: nothing here was run on Windows.
- Whether Tauri's `hide()` sets the webview controller to not visible, which suspend requires.
- The gain from a kept connection, from merged sessions and from brotli sidecar files: none was timed.
- The Android figures (cold start, sizes) and anything on a real slow network in Nepal.
- Pages read by an agent and not opened again by the author: the Microsoft WebView2 and Store pages, the Expo and React Native pages, web.dev, the FastAPI pages, the ECS page.
- The agents could not reach three sources (AWS Builders' Library, the Communications of the ACM page of "The Tail at Scale", Lighthouse's throttling page).

## 11. For the founder

1. Nothing here needs a decision to continue: P4 to P7 are inside A-29.
2. One hour on a Windows machine decides the pill's design (P9): memory at 1, 5 and 30 minutes hidden, shortcut to visible, and whether the pill is still alive after two hours hidden.
3. Surface work (P9 to P11) waits behind the brain gate by the plan of 2026-09-29; say so if it should move up.
4. The Store package (A-42) cannot come from Tauri itself; the default is Microsoft's `makeappx` with a hand-written manifest, which adds no dependency.

## 12. The API under many people at once (measured 2026-10-11)

Nothing in this report or in [report 29](29-audit-of-what-is-missing.md) had been run under load.
This section is the first run.
Every number here is measured on the development machine (Linux, 12 cores, Postgres 18 in Docker beside it), one run each, so it is a baseline and not a benchmark.

### 12.1 Method

`services/api/tests/load_run.py` starts the browser tests' server (real Postgres, DBOS and routes, a fake sign-in, a stand-in model) as one process on a database of its own, then has N people use it at the same time.
Each person signs in, confirms 18+, answers the onboarding, and then for the run's length picks what to do next with a pause of 0.2 to 1 second between: read Today (four requests), capture and ask every half second whether it is sorted, chat, chat streamed, tick a task off, read memory.
That is far busier than a person: one such person makes about three requests a second.
The driver runs on the same machine, so it takes some of the machine and adds no network.
The stand-in model answers at once unless `--thinks` gives it a time, so without it the run measures everything but the model.

### 12.2 What held

| People | Requests a second | Server | 5xx and refusals | A plain read, p50 and p95 | A chat turn, p50 and p95 |
|---|---|---|---|---|---|
| 5 | 19 | 227 MB | none | 7 and 30 ms | 85 and 173 ms |
| 20 | 54 | 232 MB | none | 44 and 237 ms | 310 and 992 ms |
| 50 | 70 | 236 MB, one core at 92 to 95% | none | 344 and 616 ms | 1.5 and 2.2 s |
| 100 | 96 | 240 MB | none | 669 ms and 2.2 s | 2.9 and 5.3 s |
| 300 | 186 | 256 MB | none | 2.2 and 7.5 s | 10 and 17 s |

1. Nothing failed: in about 13,000 requests no answer was a 5xx and the server's log held no traceback.
   Every capture stored was sorted, bar two at 300 people that were still waiting when their person stopped looking.
2. Memory did not grow with people: 227 MB at 5 and 256 MB at 300.
3. After the 300 the same process served 5 people at the speeds of the first row at once, so it recovers with nothing to clear.
4. The database pool never ran out (at most 25 connections for the app's pool and DBOS's together), so the 503 at the door (section 3.4) never fired.
5. Two requests of about 13,000 in the two largest runs (300 people, and 150 with the slow model of section 12.4) lost their connection (`RemoteProtocolError`): the test server keeps an idle connection 5 seconds, uvicorn's default, and the driver reused one as it closed.
   The API itself keeps them 75 seconds (`api/__main__.py`), so this is the test server's and not the product's.

### 12.3 What limits it

1. One process is one event loop on one core, and it is full at about 60 to 70 of these requests a second: about 15 ms of the server's own CPU for a request, counting the chat turns and the sorting of captures that run beside the reads.
   Past that nothing breaks; every request waits its turn, and the wait is the latency in the table.
   The 503 at the door looks at database connections only, so it does not shed this kind of load; shedding on the loop's delay was looked at and not built, since the answer to a full process is a second task, which the workflows already allow ([ADR 0022](../adr/0022-staging-on-ecs-fargate-with-opentofu.md)).
2. Where the CPU goes, sampled on a timer of the process's CPU time (`e2e_server.py --sample`; a second thread that looked at the loop's thread was tried first and saw mostly its calls to the database, which is when the loop lets go of the interpreter): chat turns 19%, sorting captures 13%, the check of who is asking 14%, writing JSON schemas out again for every model call 7%, opening database connections 4%.
   The rest is SQLAlchemy and psycopg spread thin over every statement.
3. The check of who is asking ran on every signed-in request as two transactions, each on a connection of its own.
   It is one now (`db.accounts.signed_in_user`; a test counts one connection for a signed-in request, and fails on the code as it was).
   At 20 people a plain read went from 44 to 32 ms at the median and a chat turn from 310 to 237 ms, one run each; at 50 and more the loop is full either way and the runs do not tell the two apart.
4. A tool's schema hash and the reply's schema were written out again on every chat turn to name its prompt; they are worked out once a type now.
   The tools themselves and the agent are still built per turn (section 3.4): sharing them would change nothing the model reads, and it was left because the gain is a few milliseconds of a turn that waits seconds for its model.
   A second sampling the same day, after those two, still found 5.8% of the server's CPU writing schemas out: each tool's arguments as the model is shown them, once for every tool of every turn (a sixth of a turn's own work), and the answer's schema each time the agent that sorts a capture or files facts was built. The first is worked out once a type and copied for each turn, and those two agents, which have no tools and no state, are built once a process. Sampled again: 0.7%. The requests a second of a full process did not move by more than one run differs from the next.
5. The pool keeps 5 connections and opens up to 10 more, which are closed again as they come back, so a burst opens connections over and over.
   Left as it is: 4% of the server's CPU at a load no pilot will reach, against more idle connections held on a small database.

### 12.4 With a model that takes three seconds

The same run with `--thinks 3`, which is about what a free endpoint takes for a short answer.

| People | A chat turn, p50 and p95 | A capture until it is sorted, of those seen sorted | Captures still unsorted after 40 looks, half a second apart |
|---|---|---|---|
| 5 | 3.06 and 3.08 s | 4.1 and 6.3 s | 0 of 13 |
| 50 | 3.19 and 4.5 s | 10 and 21 s | 46 of 100 |
| 150 | 5.6 and 8.5 s | 18 and 40 s | 105 of 138 |

1. Chat holds: 50 people waiting on a model at once cost a turn a tenth of a second over the model's own three, and no connection is held while it waits.
2. Captures do not: background work runs eight at a time in a process (`worker_concurrency=8` on the memory queue and on the queue of rituals and readings, `api/workflows.py`), and one capture holds its place for the model call that reads it and the one that files its facts.
   So one process sorts between one and two captures a second however idle it is (the server was at 58% of a core at 50 people), and what arrives faster waits; the person sees "Kept, not sorted yet", and nothing is lost.
3. The same limit is on the morning plan, which everyone in one time zone is owed at the same minute: at eight in flight and about five seconds a plan, 300 people are served in about three minutes and 5,000 in about fifty.
   My reading, from the queue's limit and not from a run.
   Run later the same day (`services/api/tests/morning_run.py`: everyone captures two tasks, then every person's next morning plan is queued at once, with a three-second model): 300 plans took 156 seconds on one process, 1.9 a second, half of the people waiting 80 seconds; on two processes 79 seconds, 3.8 a second. Nobody was left without a plan and nobody had two. That is a little better than reckoned, since a plan is one model answer of three seconds and not five; at that rate 5,000 people in one time zone would wait up to 44 minutes on one process.
4. The number was left at eight on purpose.
   On the free keys the limit that binds first is the providers' own, and background work that asked for more at once would take the answers a chat turn is waiting for.
   It is the number to raise, and to split between chat and background work, once the keys are paid for (A-30) and staging shows what a task carries; until then a second task doubles it.

### 12.5 Killed in the middle of its work

`services/api/tests/crash_run.py` starts the same server with a model that takes three seconds, has 30 people each send one capture that is sorted, then one more thing each (a chat turn, a streamed turn or a capture), and kills the server with SIGKILL while those are under way.
A second server is started on the same database, keys and files, and the run waits for what [ADR 0030](../adr/0030-turn-state-that-survives.md) promises, read the way a person would see it: each capture sorted once, each message answered once.
With `--spread` each person sends at a moment of their own before the kill, so one kill finds work not yet at the model, waiting for it, and writing what it said.

| Run | Under way at the kill | Came to its end | Lost | Twice |
|---|---|---|---|---|
| All sent together, killed 1.5 s later | 10 chat turns, 10 streamed turns, 10 captures | captures 16 to 27 s after the kill, turns at 345 s | 0 | 0 |
| Captures only, sent over 2, 4, 6 and 8 s, killed at the end of that (four runs) | 120 captures, each with a fact | 3 to 34 s after the kill | 0 | 0 |
| After the fix of section 12.6: sent over 5 s, killed at the end of that | 10 chat turns, 10 streamed turns, 10 captures | captures 4 to 14 s, turns that were cut off at 352 s | 0 | 0 |
| The same, with a message sent again answered at once | 10 chat turns, 10 streamed turns, 10 captures | captures 4 to 18 s, turns 4 to 8 s | 0 | 0 |
| The same, with nobody sending again | 10 chat turns, 10 streamed turns, 10 captures | captures 4 to 24 s, turns 4 to 14 s | 0 | 0 |

1. The server was up again 2.5 to 4.5 seconds after the kill.
2. A capture is taken up when the next process starts, and its fact is in what Sakha knows once.
3. A chat turn cut off was answered late by the sweep that looks every five minutes for messages five minutes old, so about six minutes after the kill, and the person whose client sent the same message again in that time was told Sakha was still answering, which nobody was.
   Changed the same day: a message is stored with the id of the process that took it (migration 0048), and a message sent again whose process no longer holds its lock (section 12.6) is answered then and there.
   The last row of the table: turns answered 4 to 8 seconds after the kill, and 1 to 5 seconds when another process had stayed up.
   The web app does not send again; it reads the conversation until the reply is there. So a process also looks, each time it looks for a dead process's workflows, for recent messages a dead process took and never answered (`cut_off_turns()`, migration 0049, ids only), and queues each for its answer once.
   With nobody sending again (`crash_run.py --reads`): turns answered 4 to 14 seconds after the kill, and 1 to 21 seconds when another process had stayed up and found them at its next look.
   The five-minute sweep stays for what this does not see: a message stored before there were ids, and (until the correction in section 12.7) a turn that failed in a process that lives on.
4. One run each, on one machine, with a stand-in model: this shows the path works, and is not a rate of anything.

### 12.6 Two processes on one database, and a fault found

`load_run.py --processes 2` starts a second server on the same database, and each person's requests go to either at random.

| 50 people, 30 s | One process | Two processes |
|---|---|---|
| Requests a second, model answers at once | about 65 (section 12.2) | 113 |
| A plain read, p50 | 344 ms | about 105 ms |
| Memory | 227 to 256 MB over all of section 12.2 | 466 MB at most |
| With a 3 s model: captures still unsorted after 40 looks | 21 of 65 | 0 of 81 |
| With a 3 s model: a capture until sorted, p50 and p95 | 10 and 22 s | 6.0 and 11 s |

No answer was a 5xx and the logs held no traceback.

The fault: a process that started beside one already running took that one's running workflows and ran each again while the first was still going.
Measured before the fix: 12 people each sent a capture to a server whose model took eight seconds, a second server was started on the same database a second later, and 8 workflows were started twice and 6 people had the same task twice.
The cause is in how DBOS recovers.
At its start a process takes up every workflow left running under its own executor id, and every process has the same id, `local`, unless it is given one; DBOS's page on recovery says an application run as more than one executor should give each an id, and that without its hosted Conductor the recovery of a dead executor's workflows is the application's to manage ([DBOS](https://docs.dbos.dev/production/workflow-recovery), checked 2026-10-11).
One process alone is served well by the default, which is why the crash runs above passed.
A deploy that starts the new task before the old one stops is two processes for a while, so on staging every deploy would have doubled what was in flight.

What changed:

1. Each process runs under an id of its own and holds a Postgres advisory lock named after it on a connection it keeps open (`pa_sakha_api.alive`).
   The lock is gone the moment the process is, with no clock to trust.
   At its start and every 30 seconds a process asks, for each other id that has work running, whether its lock is free, and puts a dead process's work back on the queue.
2. Sorting a capture is safe when run twice at once: the record that the capture is sorted is written first in the transaction that writes the tasks and facts, so a second run waits for the first to commit and then writes nothing.
   Before, both runs passed the check at the top, both called the model and both wrote.
3. The same run after the fix: 0 workflows started twice, nothing doubled; the crash run still passes, the next process taking up the dead one's captures at its start.
4. One of two processes killed and none started after it (`crash_run.py --beside`, two runs): the one that stayed took up the dead one's work at its next look. 40 captures were sorted once, 1 to 31 seconds after the kill, and 20 turns were answered once, those cut off at 370 seconds; nothing lost, nothing twice.
5. One of two processes stopped the way a deploy stops a task (`--beside --gently`, SIGTERM, nobody sending again): it finished the requests it had, and all 30 pieces of work had come to their end 4 seconds after the signal, nothing lost, nothing twice, no traceback in either log.
   A process lets its lock go only after its own workflows have stopped; it let go first as first built, which for a moment offered its still-running work to the other.
6. Background work is eight at a time in each process, counted by DBOS in the process's own memory, so a second task doubles it, as section 12.4 said (the table's last two rows).
   Corrected the same day: this line first said the count was shared until each process had an id of its own; reading DBOS's queue runner showed it never was.

What is left: a process whose database connection dropped holds no lock for up to 30 seconds, and another may take up work it is still doing.
When the database fails over, every process loses its lock at the same moment; a process that has just got its own lock back therefore takes nothing at that look, or the first one back would have taken the running work of all the others (a test ends the lock's connection from outside).
So the workflows a person would see the result of were each read, and tried, run twice at once:

| Workflow | Run twice at once |
|---|---|
| Sorting a capture | Wrote its tasks and facts twice; fixed as above |
| The late answer to a held or unanswered chat message | Stored two replies, and "I did not get to answer this message" twice; fixed: the write takes a lock for the person and looks again whether the message still waits (two tests ran two at once and failed on the old code) |
| The morning, evening and weekly message | Safe as built: the day's row is claimed under a unique constraint before the message is posted |
| A reminder | Safe as built: claimed under a unique constraint for its due time |
| Reading a picture | Safe as built: written under the attachment's row lock |

Not closed: a late turn's model can call a tool that writes (a task added) in both runs before either stores its reply.
A turn run again after a crash is kept from that by reading what the first attempt wrote (ADR 0030); two runs at the same moment each see nothing written yet.
The night's filing, the calendar sync and the sweeps were read as rewriting the same rows and were not tried.

What else a process keeps to itself, read for the same reason (state that two processes do not share):

- The alert sender's six hours of quiet for a finding and its ten alerts an hour are counted in each process (`pa_sakha_core.alerting`), so two processes can each send the same finding once, and a restart forgets the quiet. The sender is off until Q-56 is answered; the count belongs in the database when it is turned on for more than one task.
- The limit on how many links one person may have fetched in a while is counted in each process (`pa_sakha_core.links`), so two processes allow twice as many.
- The cache of each person's decrypted facts and the cache of data keys are in each process by design: the first is checked against `users.memory_version` on every use, the second is named by key version.
- A scheduled workflow has one id for each tick, so two processes run each sweep once.

### 12.7 Every database connection ended part way

`load_run.py --cut-at 15` ends every connection to the database fifteen seconds into the run, from outside, which is what a database that restarts or fails over looks like to the API, without the time it is away.

| Run, a 1 s model | Connections ended | Requests that failed | Captures sorted |
|---|---|---|---|
| 20 people, 60 s, one process | 12 | 1 of 2,667: a chat turn answered 500 | 127 of 127 |
| 30 people, 60 s, one process, after the change below | 13 | 0 of 3,773 | 162 of 162 |
| 30 people, 60 s, two processes, after the change below | 26 | 0 of 4,103 | 216 of 216 |

1. The pool tests a connection before it hands it out, so a request that began after the cut never saw it; DBOS reconnected by itself, and each process took its liveness lock again at its next look and took nobody's work (section 12.6).
2. The one request that failed was in the middle of a statement.
   Such a request now answers 503 with `retry-after`, as one ended by a deadline does, since nothing of its transaction was kept and the next request gets a new connection (a test ends the connection of a request that waits on a row).
   The later two runs happened to have no request in a statement at that moment, so they show no 503 either; the test is what holds the change.
3. A chat turn that fails this way has stored the person's message and no reply.
   Sent again to the same process it was told Sakha was still answering, and waited for the sweep.
   A process now knows which client ids it is answering at the moment, so the same id sent again after its turn has ended without a reply is answered then and there (a test breaks a turn and sends again, and also sends again while the first is still running).
   Sent again to another process it still waited for the sweep, since that process saw the first one alive.
   Corrected the same day: a process whose turn fails marks the message as left (`taken_by` set to `left`, the one column of a message the app may change, migration 0050), so the other process answers it when it is sent again, and a look for cut-off turns finds it within 30 seconds for the person who only reads. A test holds the first process's lock, breaks its turn and sends again as a second process. When the mark cannot be written either, the sweep finds the message as before.
4. Not run: the database away for a minute. Every request in that time would wait for a connection and be turned away at the door with 503, which the door's own test covers; the workflows' own retries were not watched through it.

### 12.8 Not measured

- Anything over a network, or against a hosted database, where each of a request's round trips costs more.
- A run of hours. The longest was 25 minutes (2026-10-11): 20 people on one process with a three-second stand-in model, 49,827 requests, every one answered 200, 120 sign-in renewals.
  The process held 245.3 MB at the first sample and 252.8 MB at the last, rising 5.6 MB over the first 12 minutes and 1.6 MB over the last 12 (251.2 to 252.8), with 38 to 49 open files and 21 database connections throughout and no error in its log.
  That is a plateau by the look of it and not a proof of one: a leak of a few kilobytes a minute would show only over hours.
  Captures took 6.2 s at the median and 14.4 s at p95 to be sorted, the longest 21 s; 29 of 1,671 were not sorted within the tool's 20 seconds of looking, because the queue is full at about 1.1 captures a second (each capture asks the model twice).
  A first try with 30 people read 401 on most requests after the fifth minute: the tool did not renew its sign-in, and the tokens last five minutes. It renews now, as an app does, and that first try is not a reading.
- Uploads, links, pictures, the calendar and the rituals at their hour.
- More than three processes, and three for longer than five minutes. Three processes on one database (2026-10-11, 30 people, 300 seconds, a three-second stand-in model): 14,581 requests, all answered 200, 30 sign-in renewals, no error in any log; 713 MB in all after the run (about 238 MB each) and 39 database connections.
  Captures took 3.6 s at the median and 6.1 s at p95 to be sorted, the longest 7.1 s, none unsorted, where one process at 20 people took 14.4 s at p95: the queue holds eight at a time in each process, so three processes sort about three times as many.
  Whether any capture was sorted twice was not checked in this run (`crash_run.py` does).
- A process that loses its database connection while it works is section 12.7.
