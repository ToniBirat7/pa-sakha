# Staging and production in OpenTofu

The shape of [ADR 0022](../../docs/adr/0022-staging-on-ecs-fargate-with-opentofu.md), accepted on 2026-10-11 (A-66).
Staging and production are the same files under another `environment`.
Written and checked with OpenTofu 1.12.7 (`tofu fmt -check`, `tofu validate`); never applied, because there is no AWS account behind it yet.

## What it makes

- A VPC in ap-south-1 with two public subnets (the load balancer and one NAT gateway) and two private ones (the tasks and the database).
- An Application Load Balancer: TLS ends there, with an ACM certificate you give it.
  The site's `/v1/*` goes to the API, checked on `/ready`, and everything else to the web image.
  Both are on one host, so the session cookie stays first-party (ADR 0019).
  The idle timeout is 120 seconds, above a chat turn's deadline.
- ECS on Fargate: an `api` service, a `web` service and a `migrate` task definition.
  The API is given 120 seconds to stop, above its 110-second drain, and a deploy starts the new task before the old one goes.
- RDS for PostgreSQL 18 in the private subnets: encrypted, seven days of backups, deletion protection and a final snapshot in production.
- Two KMS keys: the root key for people's data keys (only the API's task role may use it), and one for what the database, the logs and the secrets hold at rest.
- Secrets Manager: the database URL and the cookie secret, written by OpenTofu from generated passwords; the operator's own secrets are given by ARN in `extra_secrets`.

## Using it

1. Build and push the two images (`services/api/Dockerfile`, `apps/web/Dockerfile`) to a registry the tasks can pull from.
2. Put each provider key in Secrets Manager yourself, and list them in a `*.tfvars` file (not committed) as `extra_secrets = { PA_SAKHA_WORKOS_API_KEY = "arn:..." }`.
   A setting that holds several keys (`PA_SAKHA_GROQ_API_KEYS`) is one secret with the keys comma separated.
   Settings that are not secret (`PA_SAKHA_AUTH_MODE = "workos"`, `PA_SAKHA_WORKOS_CLIENT_ID`) go in `plain_settings`.
3. `tofu init`, then `tofu plan -var environment=staging -var-file=staging.tfvars`, then `tofu apply`.
   Keep the state in an encrypted bucket of your own (add a `backend "s3"` block); it holds the generated database password.
4. Run the migration before each API deploy, with the values `tofu output` prints:
   `aws ecs run-task --cluster <cluster> --task-definition <migrate_task_definition> --launch-type FARGATE --network-configuration "awsvpcConfiguration={subnets=[<private_subnets>],securityGroups=[<task_security_group>]}"`.
5. Point the site's name at `load_balancer_dns`.

## Not done, and why

- The state backend, the DNS record and the certificate: they belong to the AWS account.
- Uploaded files are written to the task's local disk (`LocalBlobStore`), which a deploy loses. An S3 blob store behind `documents.BlobStore` is not written yet, so documents and pictures must not be turned on in staging before it is.
- The first migration needs the `pgvector` extension and `CREATE ROLE`, which the RDS master user may do; that it works on RDS has not been tried.
- The monthly restore drill of ADR 0022 is not scheduled here.
- Alarms: CloudWatch alarms to email (A-65) are not written. The API's hourly health check and `pa_sakha_core.alerting` (Pushover) work without them.
- Cost: not yet priced into `tools/cost-model`; the NAT gateway and the load balancer are the fixed part.
- Secrets in the task environment are read at start, so a changed secret needs a new deployment.
