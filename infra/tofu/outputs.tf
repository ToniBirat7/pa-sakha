output "load_balancer_dns" {
  description = "Point the site's name at this (an alias or CNAME record)."
  value       = aws_lb.main.dns_name
}

output "cluster" {
  value = aws_ecs_cluster.main.name
}

output "migrate_task_definition" {
  value = aws_ecs_task_definition.migrate.family
}

output "private_subnets" {
  value = aws_subnet.private[*].id
}

output "task_security_group" {
  value = aws_security_group.tasks.id
}

output "root_key_arn" {
  value = aws_kms_key.root.arn
}

output "blob_bucket" {
  value = aws_s3_bucket.blobs.id
}

output "api_task_definition" {
  value = aws_ecs_task_definition.api.family
}
