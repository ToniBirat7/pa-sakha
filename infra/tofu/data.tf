# The root key for people's data keys (ADR 0021). The API's task role may use it and nothing
# else may; rotating it is `python -m pa_sakha_core.db.reseal rewrap` (report 25).
resource "aws_kms_key" "root" {
  description             = "${local.name}: wraps the data keys of people's content"
  enable_key_rotation     = true
  deletion_window_in_days = 30
}

resource "aws_kms_alias" "root" {
  name          = "alias/${local.name}-root"
  target_key_id = aws_kms_key.root.key_id
}

# A key of its own for what the database and the logs hold at rest.
resource "aws_kms_key" "storage" {
  description             = "${local.name}: database storage and logs"
  enable_key_rotation     = true
  deletion_window_in_days = 30
}

resource "random_password" "db" {
  length  = 40
  special = false
}

resource "random_password" "cookie" {
  length  = 48
  special = false
}

resource "aws_db_subnet_group" "main" {
  name       = local.name
  subnet_ids = aws_subnet.private[*].id
}

resource "aws_db_parameter_group" "main" {
  name   = "${local.name}-pg18"
  family = "postgres18"
}

# PostgreSQL 18 on RDS (ADR 0022). The master user runs the migrations, which create the
# roles the app, the rotator and reporting use and the pgvector extension.
resource "aws_db_instance" "main" {
  identifier     = local.name
  engine         = "postgres"
  engine_version = "18"
  instance_class = var.db_instance_class

  allocated_storage = var.db_storage_gb
  storage_type      = "gp3"
  storage_encrypted = true
  kms_key_id        = aws_kms_key.storage.arn

  db_name  = "pasakha"
  username = "pasakha"
  password = random_password.db.result

  db_subnet_group_name   = aws_db_subnet_group.main.name
  parameter_group_name   = aws_db_parameter_group.main.name
  vpc_security_group_ids = [aws_security_group.db.id]
  publicly_accessible    = false
  multi_az               = var.db_multi_az

  # 7 days, inside the 30-day crypto-shred bound of ADR 0017.
  backup_retention_period   = 7
  backup_window             = "20:00-21:00"
  maintenance_window        = "sun:21:30-sun:22:30"
  copy_tags_to_snapshot     = true
  deletion_protection       = var.environment == "production"
  skip_final_snapshot       = var.environment != "production"
  final_snapshot_identifier = var.environment == "production" ? "${local.name}-final" : null

  auto_minor_version_upgrade = true
  apply_immediately          = false
}

# What the tasks read. The database address is known only once the instance exists, so the
# URL is built here and nobody types the password.
resource "aws_secretsmanager_secret" "database_url" {
  name       = "${local.name}/database-url"
  kms_key_id = aws_kms_key.storage.arn
}

resource "aws_secretsmanager_secret_version" "database_url" {
  secret_id     = aws_secretsmanager_secret.database_url.id
  secret_string = "postgresql+psycopg://pasakha:${random_password.db.result}@${aws_db_instance.main.address}:5432/pasakha"
}

resource "aws_secretsmanager_secret" "cookie" {
  name       = "${local.name}/cookie-secret"
  kms_key_id = aws_kms_key.storage.arn
}

resource "aws_secretsmanager_secret_version" "cookie" {
  secret_id     = aws_secretsmanager_secret.cookie.id
  secret_string = random_password.cookie.result
}
