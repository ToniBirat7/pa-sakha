# After a bad prompt or model deploy

What to do when a change to a prompt, a tool description, an output schema or the model registry made Sakha worse for real people.
This page is a procedure, written before staging exists: every command below was run locally and none in production.
The decisions behind it are in [ADR 0027](../adr/0027-eval-program-as-release-gate.md) (nothing model-backed ships without its suite) and [ADR 0030](../adr/0030-turn-state-that-survives.md) (what a model wrote can be sent back).

Who does what: today there is one operator, the founder.
Every step here is the operator's.

## What can be undone, and what cannot

| What the bad writer produced | Undone by this page | How |
|---|---|---|
| Facts it added to memory | Yes | Section 3: each goes back to the person to confirm, and a value it replaced is active again |
| Compiled pages and the retrieval cache built from those facts | Yes, by themselves | Triggers drop every page citing a changed fact and move the person's memory version, so the next read rebuilds both |
| Facts it only confirmed again (another writer added them) | No, on purpose | They were not its words |
| Tasks, goals and reminders it created | No | They are on Today; the person can drop them. Not tracked by writer yet |
| Replies and plans already shown | No | They were read. Nothing here rewrites a message |
| Actions taken | Nothing to undo that was not approved | Every send, share, purchase or delete waited for the person's own approval (ADR 0010) |

## 1. Stop it

1. Find the commit that changed the prompt, tool, schema or registry (`git log -p` on `packages/core-py/src/pa_sakha_core/llm/models.toml` and the module of the agent that went wrong).
2. Revert it, run `tools/check.sh`, and deploy.
   A model swap is a registry change: put the tier's previous chain back and bump `version` at the top of `models.toml`, as every registry change does.
3. A turn or a sorting that the old process was still running while it drained finishes with the bad prompt; what was only queued runs on the new code.
   That is why the next step looks at what was written, not at when the deploy happened.

## 2. Name the writer

Every model call records the registry version it ran under and a hash of what the model was told (`model_calls.prompt`, `llm.registry.prompt_hash`), and so does every fact version a model wrote (`fact_versions.registry_version` and `prompt`).

```sh
.venv/bin/python -m pa_sakha_core.ops prompts --hours 48
```

It runs as the reporting role and prints, per tier, each registry version and prompt hash used in the window, when it was first seen at all, and its calls and people in the window.
A hash first seen after the bad deploy, in the tier that went wrong, is the writer.
When the registry changed and no prompt did, the writer is the registry version instead.

## 3. Send its facts back

Count first; this opens nothing and needs no keys:

```sh
.venv/bin/python -m pa_sakha_core.memory.revert --prompt <hash>
```

(or `--registry-version <n>`, or both, which narrows to calls under both).
It prints how many people the writer reached, how many live facts it would send back, how many older values it would make active again, and how many it leaves because the person confirmed or corrected them since.

Then apply it, for everyone it reached or for one person with `--user <id>`:

```sh
.venv/bin/python -m pa_sakha_core.memory.revert --prompt <hash> --apply
```

What the person sees: each fact the writer added is back under "Is this right?" in Memory and in Needs you on Today; where it had replaced an older value, both stand side by side with "Keep new" and "Keep old".
Nothing is deleted, and each change is in the fact's history with the reason.
It is safe to run again: a second run sends nothing more back.

## 4. Before the fix ships again

Run the suite that should have caught it on the fixed branch (`evals/README.md`), and add the case that shows the failure, so the gate fails on it next time (ADR 0027).

## What this page does not cover

- Tasks, goals and reminders a bad writer created: they are not yet tied to the prompt that made them.
- Telling people: whether and how they hear about it is not decided.
- A provider that changed a model behind the same name: neither the hash nor the registry version moves then, so nothing here can name the writer; only the eval gate's own runs show it.
