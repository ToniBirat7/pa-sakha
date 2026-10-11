# 0022. Staging and production on ECS Fargate and RDS, described in OpenTofu

- Status: Accepted (2026-10-11, A-66)
- Date: 2026-09-28
- Deciders: founder

## Context

ADR 0013 puts the app, workflows and data in AWS ap-south-1 (Mumbai) with RDS or Aurora Postgres, S3 and KMS; ADR 0005 makes the API and its DBOS workflows one deployable.
The deployable now exists as two images (`services/api/Dockerfile`, `apps/web/Dockerfile`), and `infra/compose.stack.yml` runs the production shape on one machine: migrations as a one-off job, the API with `/health` and `/ready` and a 20-second drain on SIGTERM, and Caddy serving the web app and proxying `/v1` so the session cookie stays first-party (ADR 0019).
RDS for PostgreSQL supports major version 18 ([AWS, 2025-11](https://aws.amazon.com/about-aws/whats-new/2025/11/amazon-rds-postgresql-major-version-18/)) with pgvector among its extensions ([RDS extension versions](https://docs.aws.amazon.com/AmazonRDS/latest/PostgreSQLReleaseNotes/postgresql-extensions.html)), both checked 2026-09-28.
Staging needs the founder's AWS account (#18), so this ADR fixes the shape before any money is spent.

## Options considered

1. ECS on Fargate behind an Application Load Balancer: a web service (the Caddy image) and an API service (the API image), a migration task run before each API deploy, RDS for PostgreSQL 18, secrets in Secrets Manager, all described in OpenTofu.
2. One EC2 instance running `infra/compose.stack.yml` with Docker, and RDS for the database.
3. Aurora PostgreSQL instead of RDS.

## Decision (proposed)

Option 1, with RDS for PostgreSQL rather than Aurora until load says otherwise.
- The API service runs at least one task; DBOS coordinates workflows across tasks through Postgres, so it scales out without a separate worker.
- The load balancer checks `/health`, and an API task counts as ready on `/ready`; deploys roll one task at a time, and the stop timeout stays above the API's 20-second drain.
- `PA_SAKHA_COOKIE_SECRET`, the WorkOS, Google and model keys, and the database URL come from Secrets Manager into the task environment; the root key for user data keys is a KMS key (the KMS wrapper is the next part of #18), never a secret in the environment.
- OpenTofu (MPL-2.0) for infrastructure as code, consistent with ADR 0014; Terraform's BSL licence is excluded.
- Backups: RDS automated backups with a 7-day window (inside ADR 0017's 30-day crypto-shred bound), and a monthly restore drill that restores a snapshot to a scratch instance and runs `alembic check` and row-count checks against it.

## Consequences

- Staging and production share one shape; option 2 would be cheaper to start but needs host patching and gives no rolling deploys.
- The images and the compose stack are already smoke-tested (`infra/stack-smoke.sh`, `tools/check.sh stack`), so the OpenTofu work is wiring, not new runtime behaviour.
- Costs for Fargate, the load balancer and RDS in ap-south-1 are to be priced into `tools/cost-model` before staging goes live.
