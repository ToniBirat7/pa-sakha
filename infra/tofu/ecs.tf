resource "aws_cloudwatch_log_group" "app" {
  name              = "/pa-sakha/${var.environment}"
  retention_in_days = var.log_days
  kms_key_id        = aws_kms_key.storage.arn
}

resource "aws_ecs_cluster" "main" {
  name = local.name

  setting {
    name  = "containerInsights"
    value = "enabled"
  }
}

data "aws_iam_policy_document" "tasks_trust" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["ecs-tasks.amazonaws.com"]
    }
  }
}

# Starting a task: pull the image, write logs, read the secrets it is given.
resource "aws_iam_role" "execution" {
  name               = "${local.name}-execution"
  assume_role_policy = data.aws_iam_policy_document.tasks_trust.json
}

resource "aws_iam_role_policy_attachment" "execution" {
  role       = aws_iam_role.execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

data "aws_iam_policy_document" "execution_secrets" {
  statement {
    actions = ["secretsmanager:GetSecretValue"]
    resources = concat(
      [aws_secretsmanager_secret.database_url.arn, aws_secretsmanager_secret.cookie.arn],
      values(var.extra_secrets),
    )
  }

  statement {
    actions   = ["kms:Decrypt"]
    resources = [aws_kms_key.storage.arn]
  }
}

resource "aws_iam_role_policy" "execution_secrets" {
  name   = "secrets"
  role   = aws_iam_role.execution.id
  policy = data.aws_iam_policy_document.execution_secrets.json
}

# What the running API may do: use the root key and its bucket, nothing else in the account.
resource "aws_iam_role" "api" {
  name               = "${local.name}-api"
  assume_role_policy = data.aws_iam_policy_document.tasks_trust.json
}

data "aws_iam_policy_document" "api" {
  statement {
    actions = [
      "kms:Encrypt",
      "kms:Decrypt",
      "kms:ReEncrypt*",
      "kms:GenerateDataKey*",
      "kms:DescribeKey",
    ]
    resources = [aws_kms_key.root.arn]
  }

  # Sealed blobs: uploaded files and the records that people's deletions happened.
  statement {
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = ["${aws_s3_bucket.blobs.arn}/*"]
  }

  statement {
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.blobs.arn]
  }

  statement {
    actions   = ["kms:Decrypt", "kms:GenerateDataKey"]
    resources = [aws_kms_key.storage.arn]
  }
}

resource "aws_iam_role_policy" "api" {
  name   = "root-key"
  role   = aws_iam_role.api.id
  policy = data.aws_iam_policy_document.api.json
}

locals {
  site_host = replace(var.site_origin, "https://", "")

  api_environment = merge(
    {
      PA_SAKHA_ENVIRONMENT         = var.environment
      PA_SAKHA_KMS_KEY_ID          = aws_kms_key.root.arn
      PA_SAKHA_BLOB_BUCKET         = aws_s3_bucket.blobs.id
      PA_SAKHA_WEB_ORIGIN          = var.site_origin
      PA_SAKHA_WEB_REDIRECT_URI    = "${var.site_origin}/v1/auth/web/callback"
      PA_SAKHA_GOOGLE_REDIRECT_URI = "${var.site_origin}/v1/connectors/google/callback"
    },
    var.plain_settings,
  )

  api_secrets = merge(
    {
      PA_SAKHA_DATABASE_URL  = aws_secretsmanager_secret.database_url.arn
      PA_SAKHA_COOKIE_SECRET = aws_secretsmanager_secret.cookie.arn
    },
    var.extra_secrets,
  )

  api_container = {
    name      = "api"
    image     = var.api_image
    essential = true
    environment = [
      for name, value in local.api_environment : { name = name, value = value }
    ]
    secrets = [
      for name, arn in local.api_secrets : { name = name, valueFrom = arn }
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.app.name
        awslogs-region        = var.region
        awslogs-stream-prefix = "api"
      }
    }
  }
}

resource "aws_ecs_task_definition" "api" {
  family                   = "${local.name}-api"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = var.api_cpu
  memory                   = var.api_memory
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = aws_iam_role.api.arn

  container_definitions = jsonencode([
    merge(local.api_container, {
      portMappings = [{ containerPort = 8000, protocol = "tcp" }]
      # The API drains for up to 80 seconds on SIGTERM and waits 25 more on turns; the task
      # waits for it.
      stopTimeout = 120
    })
  ])
}

# Migrations are a one-off task run before each API deploy:
#   aws ecs run-task --cluster <cluster> --task-definition <family> --launch-type FARGATE ...
# (see the README). They run as the master user, which creates the roles and pgvector; the
# task has no role of its own, since migrations call no AWS service.
resource "aws_ecs_task_definition" "migrate" {
  family                   = "${local.name}-migrate"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 256
  memory                   = 512
  execution_role_arn       = aws_iam_role.execution.arn

  container_definitions = jsonencode([
    merge(local.api_container, {
      command = ["python", "-m", "alembic", "-c", "/app/migrate/alembic.ini", "upgrade", "head"]
    })
  ])
}

resource "aws_ecs_task_definition" "web" {
  family                   = "${local.name}-web"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 256
  memory                   = 512
  execution_role_arn       = aws_iam_role.execution.arn

  container_definitions = jsonencode([
    {
      name         = "web"
      image        = var.web_image
      essential    = true
      portMappings = [{ containerPort = 8080, protocol = "tcp" }]
      # Requests for /v1 reach the API at the load balancer; the proxy inside this image is
      # not used here.
      environment = [{ name = "PA_SAKHA_API", value = "127.0.0.1:8000" }]
      logConfiguration = {
        logDriver = "awslogs"
        options = {
          awslogs-group         = aws_cloudwatch_log_group.app.name
          awslogs-region        = var.region
          awslogs-stream-prefix = "web"
        }
      }
    }
  ])
}

resource "aws_ecs_service" "api" {
  name            = "api"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.api.arn
  desired_count   = var.api_tasks
  launch_type     = "FARGATE"

  # One task at a time: with one task running, a new one starts before the old one goes.
  deployment_minimum_healthy_percent = 100
  deployment_maximum_percent         = 200
  health_check_grace_period_seconds  = 60

  network_configuration {
    subnets         = aws_subnet.private[*].id
    security_groups = [aws_security_group.tasks.id]
  }

  load_balancer {
    target_group_arn = aws_lb_target_group.api.arn
    container_name   = "api"
    container_port   = 8000
  }

  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }

  depends_on = [aws_lb_listener.https]
}

resource "aws_ecs_service" "web" {
  name            = "web"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.web.arn
  desired_count   = 1
  launch_type     = "FARGATE"

  network_configuration {
    subnets         = aws_subnet.private[*].id
    security_groups = [aws_security_group.tasks.id]
  }

  load_balancer {
    target_group_arn = aws_lb_target_group.web.arn
    container_name   = "web"
    container_port   = 8080
  }

  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }

  depends_on = [aws_lb_listener.https]
}
