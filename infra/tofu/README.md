# Staging and production in OpenTofu

The shape of [ADR 0022](../../docs/adr/0022-staging-on-ecs-fargate-with-opentofu.md), accepted on 2026-10-11 (A-66).
Staging and production are the same files under another `environment`.
Written and checked with OpenTofu 1.12.7 (`tofu fmt -check`, `tofu validate`); never applied, because there is no AWS account behind it yet.

## What it makes

- A VPC in ap-south-1 with two public subnets (the load balancer and one NAT gateway) and two private ones (the tasks and the database).
- An Application Load Balancer: TLS ends there, with an ACM certificate you give it.
  The site's `/v1/*` goes to the API, checked on `/ready`, and everything else to the web image.
  Both are on one host, so the session cookie stays first-party (ADR 0019).
  The idle timeout is 240 seconds, above a chat turn's 180-second deadline (it was 120 until 2026-11-04, under the deadline).
- ECS on Fargate: an `api` service, a `web` service and a `migrate` task definition.
  The API is given 120 seconds to stop: an 80-second drain, 25 seconds more for turns whose client left, then the workflows stop; a deploy starts the new task before the old one goes.
- RDS for PostgreSQL 18 in the private subnets: encrypted, seven days of backups, deletion protection and a final snapshot in production.
- Two KMS keys: the root key for people's data keys (only the API's task role may use it), and one for what the database, the logs and the secrets hold at rest.
- An S3 bucket for sealed blobs (uploaded files, and the records that a person's deletion happened), encrypted with the storage key, closed to the public and to plain HTTP; the API reads it as `PA_SAKHA_BLOB_BUCKET` and refuses to start in staging or production without it.
- Alarms by email (`alarm_email`, A-65): no API task ready, more than 10 server errors in five minutes, database CPU, database free disk, fewer API tasks running than wanted.
  The address must confirm the subscription in a mail from AWS.
- Secrets Manager: the database URL and the cookie secret, written by OpenTofu from generated passwords; the operator's own secrets are given by ARN in `extra_secrets`.

## Connections to the database

One API task opens at most 37 connections (`pa_sakha_core.db.session.connections_per_task`): the app's pool of 5 with 10 more under load, DBOS's pool of 20 and its one listening connection, and the connection that holds the task's lock.
RDS for PostgreSQL's default `max_connections` is `LEAST({DBInstanceClassMemory/9531392}, 5000)`, where the memory is the class's less what RDS keeps for itself ([AWS](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/CHAP_Limits.html#RDS_Limits.MaxConnections), checked 2026-11-04), so under 225 on `db.t4g.small`'s 2 GiB.
Five tasks (185) leave room for a migration and an operator; more need a larger class, smaller pools, or RDS Proxy.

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
- The migrations run on a local PostgreSQL 18 as a login that is not a superuser (`test_migrating_login.py`), which is how the RDS master user differs from the local one; on RDS itself they have not been tried.
- The monthly restore drill of ADR 0022 is not scheduled here.
- Alarm thresholds are first guesses; none has fired, and the topic's email subscription needs a confirming click.
  The API's hourly health check and `pa_sakha_core.alerting` (Pushover) work without them.
- Cost: the fixed part is priced in `tools/cost-model/cost_model.py` from AWS's own price files (read 2026-10-11): about 143 dollars a month with the default database, 127 with `db.t4g.micro`.
  The NAT gateway (45) and the load balancer (31) are most of what is not compute; CloudWatch, S3 and data transfer are left out.
- Secrets in the task environment are read at start, so a changed secret needs a new deployment.
