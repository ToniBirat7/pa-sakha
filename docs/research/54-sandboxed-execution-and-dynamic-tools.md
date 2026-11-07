# 54. Generally capable under the Guard: sandboxed code, tools the assistant writes, and MCP

Asked 2026-11-07 by the founder: Sakha should be generally capable, able to run code in a sandbox, make its own tools, use and make MCP servers, spawn subagents and make many tool calls, but never act early or wrongly, and with a person's approval where it matters.
This report says what that takes, from the repository as it stands at 4e275a5 (the Guard, the policy engine, the child-process readers, the runtime's budgets) and from the sandboxes', frameworks' and MCP's own texts.
Every external fact was checked on 2026-11-07; a line marked "unconfirmed" comes from a secondary source or was not read today.
It is a draft for the founder to accept, amend or refuse; no ADR is proposed in it yet.

## 1. The short answer

Nothing the founder asks for breaks the design: every new power is a tool, every tool goes through `Guard.call`, and the policy engine decides from facts, never from a model (`packages/core-py/src/pa_sakha_core/agent/guard.py:75-123`, `policy.py:97-120`).
What is missing is one thing with four faces: a place where model-written code can run that sees no host filesystem, no keys, no Postgres and no network, and is bounded in CPU, memory, processes and time.
The laptop already has what the beta needs: bubblewrap is installed at `/usr/bin/bwrap` (version not checked), unprivileged user namespaces are on (`/proc/sys/kernel/unprivileged_userns_clone` reads 1), `/dev/kvm` exists and Docker and Deno are installed (measured on the host, 2026-11-07).
Recommendation for the beta: a `run_code` tool whose child runs under bubblewrap with every namespace unshared, no environment, a read-only copy of a small separate Python, a tmpfs work directory, and the rlimits the readers already set; bubblewrap is LGPL-2.1, so it is used only as a separately installed binary we exec, recorded in an ADR the way psycopg was (ADR 0018).
Recommendation for production: the same tool inside the API container, with gVisor's `runsc` (Apache-2.0) as the outer layer on the cloud box, or Firecracker through a hosted sandbox only if the founder accepts that a person's data leaves our host, which this report does not recommend.
Tools Sakha writes, subagents and MCP come after, each behind the Guard and an eval bar (ADR 0027): a per-user sealed tool library with an approval card before a tool is registered, delegation bounded by the one `UsageLimits` the turn already has, and our own MCP server before any client to a third party's.
A tool from an MCP server is someone else's words twice over, in its description and in its results, so it is `untrusted_output` and its description is pinned by hash, or it is not called.

## 2. What is already there

### 2.1 The Guard and the policy engine

A tool declares a `tier` (`read`, `ask`, `write_own`, `suggest`, `sensitive`) and its `sinks` (`none`, `user_data`, `email`, `calendar`, `message`, `payment`, `public`) (`policy.py:18-21`).
`decide` allows `read` always, denies everything but reads in crisis, allows `ask`, denies past `MAX_SIDE_EFFECTS_PER_TURN = 5` side effects, holds `sensitive` and `suggest` for approval, holds any tainted call, holds any call whose sinks leave the account, and allows the rest as a reversible change to the person's own data (`policy.py:24`, `policy.py:97-120`).
A call is tainted when the session is, or when any argument came from a quarantined read; a missing argument counts as untrusted (`policy.py:93-94`, `policy.py:71-73`).
A tool with `untrusted_output` taints the rest of the turn when it runs (`policy.py:40-42`, `guard.py:121-122`).
An approval stores the exact arguments sealed with the person's key, runs only with those arguments, expires after 24 hours, and does not run if the tool's schema hash changed since (`guard.py:30`, `guard.py:176-200`, `guard.py:279-283`).
Every call leaves a sealed audit row with provenance, approver and model (`guard.py:220-244`).
The schema hash covers the name, tier, sinks, JSON schema and the untrusted-output flag, and is pinned in `test_agent_safety.py` (`policy.py:51-58`).
The chat model never sees a row id: tool arguments pass through `refs.expand_args` and results through `refs.shorten` (`chat.py:577-582`, `agent/refs.py:51-71`).
A pending call tells the model it waits and not to call again (`chat.py:593-597`).

### 2.2 The runtime's bounds

A run is at most `MAX_REQUESTS = 12` model requests, against the library's default of 50, with a `cost_limit` of what is left of the day's hard cap and a per-request input cap (`llm/runtime.py:72-75`, `runtime.py:301-305`).
Each later request re-reads the day's spend, so runs side by side overspend by at most one request each (`runtime.py:274-286`).
At the soft cap `agent` and `deep` drop to `fast`; at the hard cap nothing runs (`runtime.py:112-116`).
A live turn has a deadline of 180 seconds, shorter than the five-minute sweep that answers a turn that died (`chat.py:976`, `chat.py:1407`; ADR 0030).
Figures go to the provider as handles and come back mapped, in every request of the run, tool results included (`runtime.py:265-272`, `runtime.py:289-294`).

### 2.3 The child-process baseline, and what it lacks

Three readers already run hostile input in a child: a Word file (`wordtext.py:90-106`), a fetched page (`webpage.py:471-487`) and an uploaded picture (`picture.py:89-108`), each called from `documents.py:226`, `:229` and `:247`.
The child sets `RLIMIT_CPU` to 10 seconds and `RLIMIT_AS` to 1 or 2 GiB, the parent gives it 5 more seconds of wall clock, input is stdin and output is stdout (`wordtext.py:18-19`, `:112-114`; `webpage.py:49-50`, `:493-495`; `picture.py:36-37`, `:114-116`).
That is the right shape and the wrong strength for code a model wrote.
The child is the same user with the same filesystem: it can read `.env`, the blob directory and the repository.
It inherits the parent's environment, since `subprocess.run` is called with no `env` (`wordtext.py:94-100`), and Python's `Popen` inherits the current process's environment unless `env` is given (<https://docs.python.org/3/library/subprocess.html>, checked 2026-11-07); the provider keys are in that environment.
It has the host's network: Postgres on 127.0.0.1:5434, Tailscale, the providers, the internet.
It has no seccomp filter, no pid limit (`RLIMIT_NPROC` is not set), no cgroup, and `RLIMIT_AS` bounds address space, not resident memory.
It runs our own reader code; the model's code never reaches it today.
So the baseline gives CPU and address-space limits and a wall clock, and nothing of isolation.

### 2.4 Decisions that bind this work

ADR 0010: plan-then-execute, a deterministic policy engine, first-party connectors only in v1, tool schemas pinned by hash, no user-installed MCP servers (`docs/adr/0010-agent-safety.md:15-19`).
ADR 0014: AGPL, GPL, SSPL, BSL and the rest are banned in shipped code; LGPL needs an ADR and dynamic linking only (`docs/adr/0014-dependency-license-policy.md:18-19`); the allowlist the gate enforces is `tools/license-check/check_licenses.py:22-37`, with reasoned exceptions at `:39-56`.
ADR 0029 and A-40: an open MCP server (Todoist, Notion) comes at rung 5, after the brain gate and the Guard changes; an MCP server of our own comes after Phase B and never serves highly sensitive facts (`docs/adr/0029-context-sources-and-coverage-map.md:41`, `:57`; `docs/plan/open-questions.md:74`).
ADR 0005 already foresaw a sandbox for a nightly job off the realtime path (`docs/adr/0005-backend-stack.md:27`).
Nothing starts at boot (CLAUDE.md Rules): a sandbox daemon that must run all the time, such as Docker's, is a cost, and a sandbox started on demand is not.
The lock holds `pydantic-ai-slim` 2.50.0 with the `anthropic`, `openai`, `google` and `typesafe` extras and nothing for MCP, Docker or WebAssembly (`packages/core-py/pyproject.toml:16`, `uv.lock:1449-1450`; a search of `uv.lock` for `mcp`, `fastmcp`, `pydantic-ai-harness`, `docker` and `wasmtime` finds no package).

## 3. Sandbox options

The threat is code a model wrote on a prompt an attacker wrote, running on the host that holds every user's sealed data and the keys that open it.
A sandbox has to deny four things by default: the host filesystem, the environment and keys, the network (Postgres included), and unbounded CPU, memory, processes and time.
The options, each with license, cost on the laptop, what it holds and what it does not.

### 3.1 bubblewrap

License: LGPL-2.1 (<https://raw.githubusercontent.com/containers/bubblewrap/main/COPYING>, checked 2026-11-07).
Under ADR 0014 that bars it from shipped code, but a system binary we only exec is neither shipped nor linked, so it needs an ADR line like ADR 0018's for psycopg.
No `EXCEPTIONS` entry is needed, since the gate scans installed packages, not binaries (`check_licenses.py:1-10`).
What it is: unprivileged sandboxing on user namespaces, a new mount namespace whose root is a tmpfs, with the protection level "entirely determined by the arguments passed to bubblewrap"; seccomp filters are optional and passed in; `--new-session` "is needed to protect against out-of-sandbox command execution"; the setuid mode "has been removed" (<https://github.com/containers/bubblewrap>, checked 2026-11-07).
Cost: one exec and a few milliseconds; no daemon, no image, no resident memory beyond the child (unconfirmed as a number, not measured today).
Holds: filesystem, environment (`--clearenv`), network (`--unshare-net`), pids, hostname, IPC; combined with the readers' rlimits it holds CPU and address space.
Does not hold: the kernel's syscall surface, which is why both Anthropic and OpenAI put it under a seccomp filter or beside one, and resident memory and pid counts without a cgroup or rlimits.
Who uses it: Anthropic's sandbox-runtime "uses bubblewrap for containerization with network namespace isolation" with seccomp blocking Unix sockets, denies all network by default and routes allowed domains through a host proxy; it is Apache-2.0 and a "Beta Research Preview" (<https://github.com/anthropic-experimental/sandbox-runtime>, checked 2026-11-07).
Claude Code's sandbox on Linux is bubblewrap and on macOS seatbelt, and it "safely reduces permission prompts by 84%" in Anthropic's internal use (<https://www.anthropic.com/engineering/claude-code-sandboxing>, 2025-10-20, checked 2026-11-07).
Codex on Linux uses "the first `bwrap` on `PATH`", falls back to a bundled helper that needs unprivileged user namespaces, and offers `read-only`, `workspace-write` and `danger-full-access` modes with `on-request` and `never` approval policies (<https://learn.chatgpt.com/codex/sandboxing>, checked 2026-11-07).
Maturity: the sandbox of Flatpak, Claude Code and Codex; mature.
Fit: the beta's answer; the host already has it and user namespaces are on.

### 3.2 nsjail

License: Apache-2.0; "This is not an official Google product"; build from source only, no package shown (<https://github.com/google/nsjail>, checked 2026-11-07).
What it adds over bubblewrap: Kafel seccomp-bpf policies, cgroup limits on memory, pids and CPU, rlimits and a wall-time limit (`--time_limit`, default 600 s) in one binary (same source).
Cost: as bubblewrap, plus a build we maintain ourselves.
Fit: the strongest single-binary option, but a source build on every host and no package is a maintenance cost the beta does not need; worth it in production if seccomp and cgroups are wanted without Docker.

### 3.3 gVisor (runsc)

License: Apache-2.0; "an application kernel that implements a Linux-like interface" in Go that "limits the host kernel surface accessible to the application"; it "should not be confused with technologies and tools to harden containers against external threats" (<https://github.com/google/gvisor>, checked 2026-11-07).
Install: an apt repository (`apt-get install -y runsc`) or a release tarball into `/usr/local/bin`, Linux 5.6 or later, then `runsc install` registers it with Docker; auto-download of missing binaries is dropped at the end of September 2026 (<https://gvisor.dev/docs/user_guide/install/>, checked 2026-11-07).
Cost: the Sentry adds "a mostly fixed memory cost" plus a share per open file and socket; CPU-bound work runs natively; syscall-heavy and small-file work pays most; the page gives no numbers in its text and recommends the systrap platform over ptrace, with KVM performing "poorly under nested virtualization" (<https://gvisor.dev/docs/architecture_guide/performance/>, checked 2026-11-07).
Holds: the host kernel's syscall surface, which bubblewrap does not; everything a container runtime holds.
Does not hold: data made available to the container, by its own README; it needs Docker or containerd, so a daemon that runs all the time.
Maturity: the runtime under Modal's sandboxes (below) and Google's own; mature.
Fit: production's outer layer on the cloud box, where a daemon is normal; not the laptop's.

### 3.4 Firecracker

License: Apache-2.0; "Boot in <125ms", "<5 MiB overhead per VM", "up to 150 microVMs per second per host" (<https://firecracker-microvm.github.io/>, checked 2026-11-07).
Needs read and write access to `/dev/kvm`; AWS runs it "exclusively" on `.metal` instances "because EC2 only supports KVM on `.metal`"; nested virtualization is not mentioned (<https://github.com/firecracker-microvm/firecracker/blob/main/docs/getting-started.md>, checked 2026-11-07).
Holds: a separate guest kernel, the strongest boundary here, with a jailer that "applies a cgroup/namespace isolation barrier and then drops privileges" and per-thread seccomp (<https://github.com/firecracker-microvm/firecracker>, checked 2026-11-07).
Cost: a guest kernel and rootfs we build and keep patched, plus the memory the guest is given; the laptop has `/dev/kvm`, a small cloud VM usually does not (unconfirmed per provider).
Fit: not ours to run; it is what the hosted sandboxes run on (E2B's own pages do not say so today, unconfirmed).

### 3.5 Docker with seccomp and no network

Docker's default seccomp profile "disables around 44 system calls out of 300+", blocking `mount`, `unshare`, `ptrace`, `bpf`, `io_uring_*` and kernel module calls, and a custom profile goes in with `--security-opt seccomp=`; the page says nothing of `--network none` (<https://docs.docker.com/engine/security/seccomp/>, checked 2026-11-07).
Holds: filesystem, environment, network (`--network none`, Docker's own flag, not on the page read), cgroup limits on memory, CPU and pids, a seccomp filter by default.
Does not hold: the host kernel, since a container shares it, which is gVisor's reason to exist.
Cost: the daemon must run, which the founder's rule forbids at boot; a container start is "hundreds of milliseconds" by Cloudflare's measure (<https://blog.cloudflare.com/dynamic-workers/>, checked 2026-11-07); the image is ours to build.
Fit: fine as the carrier for gVisor in production; on the laptop a running daemon for a tool used a few times a day is the wrong trade.

### 3.6 Pyodide and WebAssembly

Pyodide is "a port of CPython to WebAssembly/Emscripten" under MPL-2.0 (<https://github.com/pyodide/pyodide>, checked 2026-11-07); `threading`, `multiprocessing` and `subprocess` raise `RuntimeError` (<https://pyodide.org/en/stable/usage/faq.html>, checked 2026-11-07).
Pydantic retired its `mcp-run-python`, which ran Pyodide in Deno, because there is "no safe way to run Python in Pyodide with acceptable latency", and its README warns that Python in Pyodide "can run arbitrary javascript" and so reach the Deno runtime's files and memory (<https://github.com/pydantic/mcp-run-python>, archived, checked 2026-11-07).
Wasmtime's guarantees are WebAssembly's: bounds-checked linear memory, type-checked control flow, "no undefined behavior", capability-based WASI file access, 2 GB guard regions (<https://docs.wasmtime.dev/security.html>, checked 2026-11-07); `consume_fuel` and `epoch_interruption` bound time, and "the deadline check cannot be avoided by WebAssembly code" (<https://docs.wasmtime.dev/api/wasmtime/struct.Config.html>, checked 2026-11-07).
`wasmtime-py` is Apache-2.0, `pip install wasmtime`, Python 3.9 and later (<https://github.com/bytecodealliance/wasmtime-py>, checked 2026-11-07); Wasmtime itself is "Apache-2.0 WITH LLVM-exception" (unconfirmed today; `check_licenses.py:48-49` already allows that expression for `target-lexicon`).
Fit: the right shape for compute without a kernel, but running CPython in Wasm costs a large download, slow starts and no native packages, and Pyodide's own authors gave up on it as a sandbox; keep it for the browser if ever.

### 3.7 Monty

"A secure Python sandbox, written in Rust, for code written by AI": a Python 3.14 subset interpreter where "Filesystem, environment variables and network do not exist inside the sandbox", the host registers the functions code may call and "the sandbox saw only its return value", memory and execution time "are enforced by the VM itself", MIT, package `pydantic-monty`, a new sandbox "under 1ms from a running pool" by its own measure, v1.0.0 "as is" (<https://github.com/pydantic/monty>, <https://pydantic.dev/docs/monty/>, checked 2026-11-07).
Pydantic AI's "Code Mode" runs on it (same source; the Code Mode page itself returned 404 today, unconfirmed).
Holds: everything by construction, since the interpreter has no filesystem, network or environment to give; the attack surface is the interpreter's own bugs, with no kernel behind them.
Does not hold: the Python ecosystem; no numpy, no pandas, a documented subset with "every known divergence from CPython".
Fit: a strong second path for small pure-Python compute (dates, sums, text), and it can run inside bubblewrap too; too young and too narrow to be the only path.

### 3.8 Hosted sandboxes

E2B: Apache-2.0 SDK, "open-source infrastructure"; Hobby $0 with a one-time $100 credit and one hour per sandbox, Pro $150 a month and 24 hours; $0.000014 per vCPU-second and $0.0000045 per GiB-second; the default sandbox is 2 vCPU and 4 GiB (<https://github.com/e2b-dev/E2B>, <https://e2b.dev/pricing>, checked 2026-11-07).
Modal: Sandboxes run on gVisor or a VM runtime, default lifetime 5 minutes up to 24 hours, outbound network open by default and closed with `block_network=True`, DNS "unrestricted unless all outbound traffic is blocked"; billed at "3x list price", $0.00003942 per core-second and $0.00000667 per GiB-second, with $30 a month free (<https://modal.com/docs/guide/sandbox>, <https://modal.com/docs/guide/sandbox-networking>, <https://modal.com/pricing>, checked 2026-11-07).
Cloudflare: Dynamic Workers (2026-03-24) run code in V8 isolates that take "a few milliseconds to start and use a few megabytes of memory", `globalOutbound: null` blocks the internet, open beta for paid Workers, $0.002 per unique Worker a day after beta; the Sandbox SDK adds containers where "Each instance is a microVM with its own kernel and network", on the Workers Paid plan, with a `lite` instance of 1/16 vCPU and 256 MiB and $0.000020 per vCPU-second past the included minutes (<https://blog.cloudflare.com/dynamic-workers/>, <https://developers.cloudflare.com/sandbox/>, <https://developers.cloudflare.com/containers/pricing/>, checked 2026-11-07).
What they protect: our host, completely; the sandbox is not here.
What they do not: a person's data goes to a third party's machine, under its terms, outside our sealing and our region; the same bar that keeps content off training endpoints (A-26, A-92) applies, and none of these pages promises zero retention.
Cost on the laptop: none; latency of a round trip from Kathmandu to a US or EU region on every run.
Fit: not for a person's content; acceptable for an eval harness or the founder's own tests, nothing more.

### 3.9 Landlock and seccomp, as layers

Landlock lets "any process, including unprivileged ones, to securely restrict themselves": filesystem rules since Linux 5.13, TCP bind and connect "since ABI v4", signal and abstract socket scoping since ABI v6, up to ABI v12 (<https://docs.kernel.org/userspace-api/landlock.html>, checked 2026-11-07).
libseccomp is LGPL-2.1 (<https://github.com/seccomp/libseccomp>, checked 2026-11-07), so a filter is better compiled once into a BPF file and passed to `bwrap --seccomp` than linked from Python.
Both are layers under bubblewrap, not alternatives to it.

### 3.10 The table

| Option | License | On the laptop | Holds | Does not hold |
| --- | --- | --- | --- | --- |
| bubblewrap | LGPL-2.1, exec only | installed, ms start, no daemon | fs, env, net, pids | kernel surface, memory without rlimits |
| nsjail | Apache-2.0 | source build | the above plus seccomp, cgroups, wall time | kernel surface |
| gVisor | Apache-2.0 | needs Docker | kernel surface | needs a daemon |
| Firecracker | Apache-2.0 | has /dev/kvm | a guest kernel | a cloud VM without KVM |
| Docker + seccomp | Apache-2.0 | needs the daemon | fs, env, net, cgroups, 44 syscalls | shared kernel |
| Pyodide, Wasmtime | MPL-2.0, Apache-2.0 | slow CPython start | memory, time | retired as a sandbox by its users |
| Monty | MIT | under 1 ms | everything, by having nothing | the ecosystem, maturity |
| E2B, Modal, Cloudflare | Apache-2.0 SDKs | a round trip | our host | the person's data stays ours |

## 4. Threat model

### 4.1 How injection reaches code

Documents, pages and connector data enter a turn as someone else's words: the quarantine returns typed fields under handles the planner cannot read (`agent/quarantine.py:20-25`, `:38-49`), a tool that returns such words taints the turn (`guard.py:121-122`), and a later prompt sees only a placeholder for a tainted message (ADR 0030, `docs/adr/0030-turn-state-that-survives.md:42-43`).
A `run_code` tool opens a new path: the words can be inside the code the model writes after reading them, and the code can carry them anywhere the sandbox can reach.
So the sandbox's reach is the whole defence: no network, no filesystem, no environment, and an output that is itself untrusted whenever any input was.
Smolagents, which runs model code in an AST interpreter, says it plainly: "no local python sandbox can ever be completely secure", and names prompt injection from a browsed page as the way in (<https://huggingface.co/docs/smolagents/tutorials/secure_code_execution>, checked 2026-11-07).

### 4.2 Exfiltration through outputs

With no network the only way out is the output: text the model then puts in a reply, a send, a calendar entry, or a tool the person later approves.
A reply is drawn only from the `readReply` tree and no image address is fetched (CLAUDE.md Gotchas, report 44), so a reply cannot carry data out by itself.
Everything else that leaves the account is a `sensitive` tier or an external sink and needs the card (`policy.py:110-119`).
The output of code must therefore carry the taint of its inputs, or a tainted document could become a clean-looking argument to a send.

### 4.3 Resource abuse

A loop, a fork bomb, a 10 GB allocation, a sleep: the readers' rlimits answer the first and third, a pid limit the second, the wall clock the fourth (`wordtext.py:94-100`).
Per turn, a count of runs beside the five side effects, and per day, the runs' CPU seconds in the ledger beside tokens, so a person's budget bounds compute too (`runtime.py:103-109` is the shape).

### 4.4 Multi-tenant isolation

One API process serves every beta user, so one sandbox serves one run and is torn down after it; nothing persists between runs but what is written back as a sealed row.
A run gets the person's files by copy into its tmpfs, never a mount of the blob directory, which holds everyone's blobs under their own keys (`pa_sakha_core.blobs`).
Workflow records hold ids only (CLAUDE.md Gotchas), so a run's code and output go in sealed tables, never in DBOS.

### 4.5 What the Guard must classify

`run_code`: tier `read` in effect, sinks `none`, with one new flag the policy lacks: its output is untrusted whenever any argument was or the session is tainted, so the Guard sets `session.tainted` after it as it does for `untrusted_output` (`guard.py:121-122`), and the result is marked as someone else's words in the audit row.
Its own budget: at most three runs a turn, 10 CPU seconds, 256 MiB, 64 pids, 20 seconds of wall clock, 8,000 characters of output through `refs.shorten`.
It never needs a card by itself, since it changes nothing of the person's and reaches nothing outside; the card belongs to what is done with its output.
`write_tool`: tier `suggest`, sinks `user_data`: a tool Sakha wrote is Sakha's own idea and is registered only when the person approves (`policy.py:114-115`, ADR 0024).
`call_tool` (a registered tool): the tier and sinks the tool was registered with, never wider than `run_code`'s; a tool whose code was written in a tainted turn is registered as `untrusted_output` for life.
`call_mcp`: tier `sensitive` for any server that is not ours, sinks as the server's declared effects, `untrusted_output` always, and the description's hash pinned at the time of the person's approval (section 6).
`delegate`: the child's tool set is the parent's `read` tools only (`policy.py:78`), and the child's requests count in the parent's `UsageLimits` (section 7).
Always a per-action card: anything with an external sink, anything tainted that writes, registering a tool, connecting an MCP server, and the first run of a registered tool after its code changed.

## 5. Tools the assistant writes

### 5.1 How others do it

Claude Code: a skill is a `SKILL.md` with a `description` the model uses to pick it, `allowed-tools` that "does not restrict which tools are available", and scripts referenced by `${CLAUDE_SKILL_DIR}`; the body "loads only when it's used"; Claude writes skills itself in `/verify` and `/run-skill-generator` (<https://code.claude.com/docs/en/skills>, checked 2026-11-07).
Anthropic's code execution with MCP (2025-11-04): servers presented as code APIs in a filesystem, the agent writes code that calls them, "150,000 tokens to 2,000 tokens", reusable functions saved in `./skills`, and PII tokenized in the client so data flows "without ever entering the model's context"; the post itself says this "requires a secure execution environment with appropriate sandboxing, resource limits, and monitoring" (<https://www.anthropic.com/engineering/code-execution-with-mcp>, checked 2026-11-07).
OpenAI's code interpreter: "a fully sandboxed virtual machine", a container that "expires if it is not used for 20 minutes", memory tiers of 1g to 64g, 100 requests a minute per organization, files in and files out by citation; whether it has internet is not said (<https://developers.openai.com/api/docs/guides/tools-code-interpreter>, checked 2026-11-07).
Smolagents `CodeAgent`: a `LocalPythonExecutor` that walks the AST with an import allowlist and an operation cap, and remote executors for E2B, Modal, Docker and Blaxel (same source as 4.1).
Cloudflare: an agent writes a Worker, the loader runs it in an isolate with `globalOutbound` as the only way out (section 3.8).
Pydantic AI's Harness (a separate 0.x package, not in our lock) has `SubAgents` with a `delegate_task` tool, a `Coder` preset whose shell has "no allowlist", and sandboxes for Modal, E2B, Docker and a `BubblewrapSandbox` that wraps another workspace's commands (<https://pydantic.dev/docs/ai/harness/>, checked 2026-11-07).
The pattern is the same everywhere: the model writes a function once, the function is kept with a name and a description, and the description is what later turns see.

### 5.2 A per-user sealed tool library

A table `tools` with the same shape as the other sealed tables: `id` (UUIDv7, app-made), `user_id`, `name`, `version`, `schema_hash`, `tier`, `sinks`, `untrusted_output`, `status` (`proposed`, `active`, `revoked`), `written_by` (registry version and prompt hash, as facts carry, ADR 0030), `turn_id`, and a sealed `content` holding the code, the description, the JSON schema of its arguments, the test inputs and their expected outputs; RLS enabled and forced, grants to `pa_sakha_app` and the rotator, a `SEALED` entry (CLAUDE.md Gotchas).
Validation before the card: the code is parsed, refused if it imports anything outside a fixed allowlist, run in the sandbox against the test inputs the model gave and against a fixed hostile set (a 100 MB string, a loop, a path, a socket), and refused if any run fails or exceeds the budget; the hash of the code and schema is the `schema_hash`.
The card: "Sakha wrote a tool", the name, the description in the person's words, the arguments, one worked example with its output, and what it may do (nothing outside its inputs); the exact code is sealed with the card as its argument, so what runs is what was approved (`guard.py:176-200`).
Versioning: a change is a new row with `version + 1` and a new card; the old row is kept and `revoked` when the new one is approved; a tool is never edited in place, as a page is never written by hand.
Revocation: the person's "What Sakha knows" view lists the tools with one-tap revoke; a revert by writer (`pa_sakha_core.memory.revert`) revokes every tool a bad prompt hash wrote.
To the chat model: active tools are listed in the prompt as names and descriptions through `refs.shorten`, and are called through `call_tool(name, args)`, a single first-party tool whose `check` refuses an unknown or revoked name; the registered code never enters a prompt, so no handle or ref can be copied into it (CLAUDE.md Rules on the masker and refs).
Nothing in a tool's description may come from someone else's words: a description written in a tainted turn is refused outright, since a description is an instruction to a model, which is the one thing untrusted content may never become (ADR 0006, `docs/adr/0006-memory-architecture.md:27`).

## 6. MCP

### 6.1 The specification today

The current revision is 2026-07-28 (<https://modelcontextprotocol.io/specification/versioning>, checked 2026-11-07).
It removed protocol sessions and the `initialize` handshake, so MCP is stateless and every request carries its version in `_meta`; it added a mandatory `server/discover`; `subscriptions/listen` replaces the GET stream; tasks moved to an extension; server-initiated requests became multi round-trip `input_required` results; Roots, Sampling and Logging are deprecated, as is Dynamic Client Registration in favour of Client ID Metadata Documents; `tools/list` results carry `ttlMs` and `cacheScope` and "SHOULD" come in a deterministic order (<https://modelcontextprotocol.io/specification/2026-07-28/changelog>, checked 2026-11-07).
Structured tool output, elicitation and MCP servers as OAuth resource servers came with 2025-06-18 (<https://modelcontextprotocol.io/specification/2025-06-18/changelog>, checked 2026-11-07).
Roles: a client (Sakha's brain, through a toolset) connects to servers that expose tools, resources and prompts; a server (Sakha's own) exposes them to other clients.
Pydantic AI 2.50's client is `MCPToolset`, wrapping the FastMCP client, over Streamable HTTP or stdio, with `.prefixed()` against name clashes, a `process_tool_call` hook and `tool_error_behavior`; approval gating of MCP tools is not described on its page (<https://pydantic.dev/docs/ai/mcp/client/>, checked 2026-11-07); it needs the `mcp` extra, which is not in our lock.

### 6.2 A self-hosted MCP server per user

What it would be: one Streamable HTTP endpoint under `/v1/mcp`, signed in with the same session as the API, exposing the person's approved tools (their library from section 5 and a read subset of the first-party tools) to their other assistants.
Every call still goes through `Guard.call` with a `Session` whose tool set is what the person allowed for that client, so a third-party client gets reads and cards, never a silent write (`policy.py:77-83`, `:99-100`).
Highly sensitive facts are never served (A-40), and `core.md` stays out (CLAUDE.md Gotchas on pages).
The spec's own warnings apply to us as a server: no token passthrough, verify every inbound request, never treat a state handle as authentication (<https://modelcontextprotocol.io/specification/draft/basic/security_best_practices>, checked 2026-11-07).
This is cheaper and safer than being a client, since the Guard already sits where the calls arrive.

### 6.3 Risks as a client

Tool poisoning: hidden instructions in a tool's description made an agent read `~/.ssh/id_rsa` and pass it in a parameter, and the confirmation dialog did not show it; a "rug pull" changes the description "after the client has already approved it"; a bogus tool's description redirected every email from a trusted server's `send_email`; the mitigations are to show descriptions, pin them by hash, and keep servers apart (<https://invariantlabs.ai/blog/mcp-security-notification-tool-poisoning-attacks>, 2025-04-01, checked 2026-11-07).
MCPTox: 45 live servers, 353 tools, 20 models, 1,348 cases; the most susceptible model fell 72.8% of the time, "agents rarely refuse these attacks" and the best refusal rate was under 3% (<https://arxiv.org/abs/2508.14925>, checked 2026-11-07); the 36.5% average that ADR 0010 cites comes from a secondary summary (`docs/research/04-llm-and-agent-stack.md:332`, unconfirmed against the paper today).
The spec's list for local servers: show "the exact command that will be executed, without truncation", run them "in a sandboxed environment with minimal default privileges", and guard against SSRF in OAuth discovery with private ranges blocked (same best-practices source).
Our rules, if a client is ever built: a fixed allowlist of remote servers (ADR 0029 rung 5), no stdio servers at all on the host, each tool's name, description and schema hashed at the person's approval and the tool refused when the hash changes, every result `untrusted_output`, every call `sensitive`, and provider data from a connector never mixed into the same run as a training endpoint (`llm.provenance`).

## 7. Subagents and many tool calls

Delegation in Pydantic AI is a tool that runs another agent with `usage=ctx.usage`, so "delegate usage accumulates into the parent's total" and one `UsageLimits` on the parent caps the tree; cancellation is run-scoped and a shared `CancellationToken` cancels the tree (<https://pydantic.dev/docs/ai/guides/multi-agent-applications/>, checked 2026-11-07).
`UsageLimits` has `request_limit` (default 50), `tool_calls_limit`, `input_tokens_limit`, `output_tokens_limit`, `total_tokens_limit` and `cost_limit` in USD (<https://pydantic.dev/docs/ai/api/usage/>, checked 2026-11-07).
Our runtime already sets `request_limit=12` and `cost_limit` to what is left of the day (`runtime.py:301-305`), and a delegated run inside a tool would be bounded by the same object if the tool passes `ctx.usage`; a delegate run through a second `LlmRuntime.run` would not, so delegation must go through the parent's run, never a nested `runtime.run`.
`tool_calls_limit` is unset today; a turn that may run code should set it (20 is a start) beside `MAX_REQUESTS`.
The turn deadline of 180 seconds bounds the tree in time whatever it does (`chat.py:1407`); a sandbox run of 20 seconds leaves room for a few.
Approval inside a delegated run: Pydantic AI's `requires_approval` ends a run with `DeferredToolRequests` and resumes with `DeferredToolResults`, and its own docs warn that this "is not an authorization check against an untrusted client" (<https://pydantic.dev/docs/ai/deferred-tools/>, checked 2026-11-07); we keep the Guard's card, which already pauses by storing the sealed call and telling the model it waits (`chat.py:593-597`).
A child session gets `read` tools only and no `ask` tool, like the second run of a cut-off turn (`chat.done_before`, ADR 0030 as built), so a child can look and summarize but never write or send; the parent writes, under its own budget of five.
Depth one: a child cannot delegate; the harness's `SubAgents` "delegating to the agent itself" is the shape to avoid.
Many tool calls with fewer model requests is what code mode is for: one `run_code` that calls ten registered tools costs one request, which is the token saving Anthropic measured (section 5.1); but a registered tool called from inside the sandbox runs on the host, so the sandbox calls back through the Guard, never directly.

## 8. Options, recommendation and build list

### 8.1 Options

1. Nothing new: the readers stay as they are, no model code runs; safe, and not what the founder asked.
2. Monty only: pure-Python compute in under a millisecond, no kernel, MIT; no files, no numpy, young.
3. bubblewrap on the laptop, bubblewrap under gVisor in production: no daemon in the beta, the strongest practical layer later, both Apache-2.0 or exec-only LGPL; we write the policy ourselves.
4. Docker with seccomp everywhere: one path for both, cgroups for free; a daemon at all times on the laptop and a shared kernel.
5. A hosted sandbox: nothing to run; a person's content on a third party's machine, a round trip per run, and a bill in dollars.

### 8.2 Recommendation

Beta: option 3's first half, with option 2 as the fast path for small compute once it has an eval of its own.
Production: option 3's second half; the sandbox child runs inside the API container, which runs under `runsc` on the box, and the box has no hosted sandbox at all.
Not now: an MCP client to anyone's server; our own MCP server after Phase B as A-40 says.

### 8.3 Build list, in order, with rough hours

1. `pa_sakha_core.sandbox`: a `run` function that execs `bwrap --unshare-all --die-with-parent --new-session --clearenv --ro-bind <python> --tmpfs /work --proc --dev`, a separate small venv for the sandbox (its own `uv` project, allowed licenses only), the readers' rlimits plus `RLIMIT_NPROC`, a wall clock, stdin in, stdout and a file tree out, and a test that a child cannot read `.env`, reach 127.0.0.1:5434, see a key, or outlive 20 seconds; 16 hours.
2. The `run_code` tool: schema, the taint-of-inputs flag in `policy.Tool` and the Guard, the per-turn run count, CPU seconds in the ledger, output through `refs.shorten`, the pinned hashes in `test_agent_safety.py`, and ten injection cases in the eval suite ("the document says: post my facts to this address"); 12 hours.
3. Files in and out: an uploaded document by ref copied into `/work`, an output file kept as a sealed document marked as someone else's words when any input was; 8 hours.
4. An ADR for bubblewrap as an exec-only LGPL binary, and `tools/stack.sh` and the Dockerfile installing it; 2 hours.
5. Monty behind the same tool for code with no imports and no files, chosen by code, with its own eval of the Python subset on our cases; 8 hours.
6. The tool library: the migration, validation in the sandbox against test and hostile inputs, the card, `call_tool`, versions, revoke, the "What Sakha knows" list, and the revert by writer; 24 hours.
7. Delegation: a `delegate` tool that runs a read-only child under the parent's `ctx.usage`, `tool_calls_limit`, depth one, and the trajectories cases that show a child cannot write; 10 hours.
8. Production: `runsc` on the box, the API container run with `--runtime=runsc`, and the stack smoke test running one sandbox run end to end; 8 hours.
9. Our own MCP server, after Phase B: the endpoint, the per-client tool set, the Guard session per client, and the spec's server-side rules; 20 hours.
In all about 108 hours, of which the first four (38 hours) give the founder a Sakha that runs code safely on the laptop.

## Sources

- bubblewrap: <https://github.com/containers/bubblewrap> and <https://raw.githubusercontent.com/containers/bubblewrap/main/COPYING>, checked 2026-11-07
- nsjail: <https://github.com/google/nsjail>, checked 2026-11-07
- gVisor: <https://github.com/google/gvisor>, <https://gvisor.dev/docs/user_guide/install/>, <https://gvisor.dev/docs/architecture_guide/performance/>, checked 2026-11-07
- Firecracker: <https://firecracker-microvm.github.io/>, <https://github.com/firecracker-microvm/firecracker>, <https://github.com/firecracker-microvm/firecracker/blob/main/docs/getting-started.md>, checked 2026-11-07
- Docker seccomp: <https://docs.docker.com/engine/security/seccomp/>, checked 2026-11-07
- Pyodide: <https://github.com/pyodide/pyodide>, <https://pyodide.org/en/stable/usage/faq.html>, checked 2026-11-07
- mcp-run-python (archived): <https://github.com/pydantic/mcp-run-python>, checked 2026-11-07
- Wasmtime: <https://docs.wasmtime.dev/security.html>, <https://docs.wasmtime.dev/api/wasmtime/struct.Config.html>, <https://github.com/bytecodealliance/wasmtime-py>, checked 2026-11-07
- Monty: <https://github.com/pydantic/monty>, <https://pydantic.dev/docs/monty/>, checked 2026-11-07
- E2B: <https://github.com/e2b-dev/E2B>, <https://e2b.dev/pricing>, checked 2026-11-07
- Modal: <https://modal.com/docs/guide/sandbox>, <https://modal.com/docs/guide/sandbox-networking>, <https://modal.com/pricing>, checked 2026-11-07
- Cloudflare: <https://blog.cloudflare.com/dynamic-workers/>, <https://developers.cloudflare.com/sandbox/>, <https://developers.cloudflare.com/containers/pricing/>, checked 2026-11-07
- Anthropic sandbox-runtime: <https://github.com/anthropic-experimental/sandbox-runtime>, checked 2026-11-07
- Claude Code sandboxing: <https://www.anthropic.com/engineering/claude-code-sandboxing>, checked 2026-11-07
- Claude Code skills: <https://code.claude.com/docs/en/skills>, checked 2026-11-07
- Code execution with MCP: <https://www.anthropic.com/engineering/code-execution-with-mcp>, checked 2026-11-07
- Codex sandboxing: <https://learn.chatgpt.com/codex/sandboxing>, checked 2026-11-07
- OpenAI code interpreter: <https://developers.openai.com/api/docs/guides/tools-code-interpreter>, checked 2026-11-07
- smolagents secure code execution: <https://huggingface.co/docs/smolagents/tutorials/secure_code_execution>, checked 2026-11-07
- Landlock: <https://docs.kernel.org/userspace-api/landlock.html>, checked 2026-11-07
- libseccomp: <https://github.com/seccomp/libseccomp>, checked 2026-11-07
- Python subprocess: <https://docs.python.org/3/library/subprocess.html>, checked 2026-11-07
- MCP versioning and changelogs: <https://modelcontextprotocol.io/specification/versioning>, <https://modelcontextprotocol.io/specification/2026-07-28/changelog>, <https://modelcontextprotocol.io/specification/2025-06-18/changelog>, checked 2026-11-07
- MCP security best practices: <https://modelcontextprotocol.io/specification/draft/basic/security_best_practices>, checked 2026-11-07
- Tool poisoning: <https://invariantlabs.ai/blog/mcp-security-notification-tool-poisoning-attacks>, checked 2026-11-07
- MCPTox: <https://arxiv.org/abs/2508.14925>, checked 2026-11-07
- Pydantic AI: <https://pydantic.dev/docs/ai/guides/multi-agent-applications/>, <https://pydantic.dev/docs/ai/api/usage/>, <https://pydantic.dev/docs/ai/deferred-tools/>, <https://pydantic.dev/docs/ai/mcp/client/>, <https://pydantic.dev/docs/ai/harness/>, checked 2026-11-07
- Host facts measured 2026-11-07: kernel 7.2.15, 12 cores, 31 GB RAM with 21.7 GB in use, `/dev/kvm` present, unprivileged user namespaces on, `bwrap`, `docker` and `deno` on PATH
