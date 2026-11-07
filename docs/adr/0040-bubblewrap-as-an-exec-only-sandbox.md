# 0040. bubblewrap (LGPL-2.1) as the sandbox the API execs, never links

- Status: Proposed (Q-84)
- Date: 2026-11-07
- Deciders: founder
- Refines: [0014](0014-dependency-license-policy.md), [0010](0010-agent-safety.md)

## Context

The founder asked on 2026-11-07 for a Sakha that can run code of its own in a sandbox on the server, make tools and use them (A-107).
[Report 54](../research/54-sandboxed-execution-and-dynamic-tools.md) read the options against the host and the license policy: the readers' child processes keep the host's filesystem, environment and network (section 2.3), so code a model wrote on a prompt an attacker wrote needs a boundary that denies all four by default (section 3).
bubblewrap is that boundary on the laptop today: installed (`bwrap` 0.13.1), unprivileged user namespaces on, no daemon, a few milliseconds to start, the sandbox of Flatpak, Claude Code and Codex ([bubblewrap](https://github.com/containers/bubblewrap), checked 2026-11-07).
It is LGPL-2.1 ([COPYING](https://raw.githubusercontent.com/containers/bubblewrap/main/COPYING), checked 2026-11-07), which ADR 0014 keeps out of shipped code and allows only by an ADR with dynamic linking.
The API would not link it at all: it execs a system binary with arguments, as it execs nothing else today, and ships no copy of it.
The alternatives weigh worse for the beta: nsjail (Apache-2.0) is a source build on every host; gVisor and Docker need a daemon running at all times, which the founder's rule against anything starting at boot forbids on the laptop; a hosted sandbox puts a person's content on a third party's machine (report 54 sections 3.2 to 3.8).

## Decision

- The API may exec `/usr/bin/bwrap` (or the first `bwrap` on `PATH`) to run model-written code, with every namespace unshared, no environment, a read-only copy of a separate small Python, a tmpfs work directory, the readers' resource limits plus a process limit, and a wall clock of 20 seconds (report 54 section 8.3, step 1).
- bubblewrap is never linked, vendored, modified or bundled into any artifact we ship; it is installed by the host's package manager, and `tools/stack.sh` and the production Dockerfile install it the same way.
- The license gate scans installed packages, not binaries, so no exception entry is needed; this ADR is the record ADR 0014 asks for.
- In production the same child runs inside the API container under gVisor's `runsc` (Apache-2.0), the outer layer the laptop does not need.
- Every run goes through the Guard as a tool call (`run_code`, tier `read` in effect, sinks none): its output is untrusted whenever any input was, and what is done with the output needs the card any other action needs (ADR 0010).

## Consequences

- A self-hosted or shipped server artifact would carry no bubblewrap of its own; it would need the binary installed on the host, which the install notes say.
- A sandbox escape in bubblewrap is a host escape on the laptop (no kernel surface boundary, report 54 section 3.1): the beta's tool runs under it only after the test that a child cannot read `.env`, reach Postgres, see a key or outlive its wall clock passes, and the API's process holds the keys in its environment only until a keyring rotation moves them (open).
- Monty, a Python-subset interpreter with no filesystem or network by construction (MIT), may run small pure computations without the sandbox once it has an eval of its own (report 54 section 3.7); that is a later decision.
