# Responding to alerts

This is the operator's procedure for alerts from [alerting.py](../../packages/core-py/src/pa_sakha_core/alerting.py), the hourly [provider watch](../../services/api/src/pa_sakha_api/workflows.py) and the staging [CloudWatch alarms](../../infra/tofu/alarms.tf).
The sender is off until both Pushover settings exist; [infra/tofu/README.md](../../infra/tofu/README.md) records confirmation of the CloudWatch email subscription as an outstanding deployment step ([alerting.py](../../packages/core-py/src/pa_sakha_core/alerting.py)).
The alerts contain endpoint ids, counts, logger names or message templates, never a person's content or user id; open the application logs only in the authorized operations environment ([alerting.py](../../packages/core-py/src/pa_sakha_core/alerting.py)).

## First response

1. Record the alert kind, time, environment and whether it repeats; one watch is sent at most once per six hours and at most ten alerts of any kind are sent per hour by one process ([alerting.py](../../packages/core-py/src/pa_sakha_core/alerting.py)).
2. Check `/ready` and the API task and database status before interpreting an empty report as healthy.
3. Run the command named below with the reporting role against the affected database, then read the matching API log window and deploy history.
4. If an alert sender fails, its warning is in the logs, so check the sender configuration and delivery separately; silence is not evidence of recovery.

## What each alert means

| Alert | Read first | Next action |
|---|---|---|
| `provider watch` with unanswered attempts | `.venv/bin/python -m pa_sakha_core.ops health --hours 24 --check` | Read the endpoint's failed and rate-limited counts, p95 and recent API logs; keep an unhealthy endpoint out of the registry chain until it is sound. |
| `provider watch` with a key slot at 80% or 100% of its cap | `.venv/bin/python -m pa_sakha_core.ops health --hours 24 --check` | Check the affected slot's request and token counts and the registry cap; restore capacity or route to another approved endpoint. |
| `service level` for a turn, capture or ritual below target | `.venv/bin/python -m pa_sakha_core.ops levels --hours 24 --check` | Check `ops health` for provider trouble, then the workflow and API logs for the affected level; if it followed a model deploy, run `ops prompts --hours 48` and follow [after a bad model deploy](after-a-bad-model-deploy.md). |
| An urgent error-level logger template | `.venv/bin/python -m pa_sakha_core.ops health --hours 24 --check` and `.venv/bin/python -m pa_sakha_core.ops levels --hours 24 --check` | Find the matching error in API logs using the logger and time, then trace the failed operation; the alert includes the template only, so do not infer its values. |
| A WorkOS deletion pending over 24 hours, sent as an urgent error-level template | `.venv/bin/python -m pa_sakha_core.ops levels --hours 24 --check` for service context | Check the deletion workflow and the `identity_deletions_owed` queue, then restore the WorkOS deletion path; the person's database rows must stay deleted ([workflows.py](../../services/api/src/pa_sakha_api/workflows.py)). |
| CloudWatch `api-unhealthy` | `.venv/bin/python -m pa_sakha_core.ops levels --hours 24 --check` if the reporting DB is reachable | Check `/ready`, ECS task health and startup logs; restore a ready task before routing traffic to it. |
| CloudWatch `api-5xx` | `.venv/bin/python -m pa_sakha_core.ops health --hours 24 --check` and `ops levels --hours 24 --check` | Read the 5xx logs and the latest deploy; roll back a faulty deploy by [after a bad model deploy](after-a-bad-model-deploy.md) when it changed model behavior. |
| CloudWatch `db-cpu` or `db-storage` | `.venv/bin/python -m pa_sakha_core.ops levels --hours 24 --check` | Check RDS CPU or free storage, active queries and recent migrations before changing capacity or workload; the thresholds are in [alarms.tf](../../infra/tofu/alarms.tf). |
| CloudWatch `api-tasks` | `.venv/bin/python -m pa_sakha_core.ops levels --hours 24 --check` if reachable | Compare running and desired ECS tasks, inspect task exits and service events, and restore the desired ready count. |

`ops health` reports provider attempts, rate limits, failures, p95 and key usage, while `ops levels` reports the three accepted service measures and marks a result below target only after enough cases ([ops.py](../../packages/core-py/src/pa_sakha_core/ops.py)).
The CloudWatch alarm thresholds are configuration guesses that have not fired in staging ([infra/tofu/README.md](../../infra/tofu/README.md)).
For a recovery notice from the configured `ok_actions`, repeat the readiness and command checks before closing the incident ([alarms.tf](../../infra/tofu/alarms.tf)).

## When to stop the API

Stop serving new API traffic if an alert or its logs show cross-user access, exposed unsealed content, unsafe writes, an account deletion that can be undone by a restore, or a key that no longer protects the data it should.
Keep the API off a restored database until [after a restore](after-a-restore.md) has replayed and checked deletions; use [after a key compromise](after-a-key-compromise.md) if key use is suspect.
For a provider outage, a slow level or a task shortage with intact data controls, restore the failed service or roll back the deploy while keeping healthy API tasks available.
Record the time service was stopped or restored, the command outputs and the evidence that the unsafe path is closed before re-enabling traffic.
