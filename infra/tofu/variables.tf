variable "region" {
  type    = string
  default = "ap-south-1"
}

variable "environment" {
  description = "staging or production: the same shape under another name."
  type        = string

  validation {
    condition     = contains(["staging", "production"], var.environment)
    error_message = "environment is staging or production."
  }
}

variable "api_image" {
  description = "The API image with its tag or digest, from a registry the task can pull from."
  type        = string
}

variable "web_image" {
  description = "The web (Caddy) image with its tag or digest."
  type        = string
}

variable "certificate_arn" {
  description = "An ACM certificate in the region for the site's name; TLS ends at the load balancer."
  type        = string
}

variable "site_origin" {
  description = "The site's address as people type it, such as https://staging.example.com: the web origin and the sign-in redirects are built from it."
  type        = string
}

variable "api_tasks" {
  description = "API tasks to run. Work (DBOS), stream tickets and the link throttle are shared through Postgres (hardening backlog B3); each task learns provider rests for itself, and the caps of three turns and three live sockets a person hold per task."
  type        = number
  default     = 1
}

variable "api_cpu" {
  type    = number
  default = 512
}

variable "api_memory" {
  description = "MiB. One API process held about 250 MB under 20 people for 25 minutes (report 28 section 12.8)."
  type        = number
  default     = 1024
}

variable "db_instance_class" {
  type    = string
  default = "db.t4g.small"
}

variable "db_storage_gb" {
  type    = number
  default = 20
}

variable "db_multi_az" {
  type    = bool
  default = false
}

variable "extra_secrets" {
  description = <<-EOT
    Settings that come from secrets the operator keeps in Secrets Manager: the environment
    variable's name (PA_SAKHA_WORKOS_API_KEY, PA_SAKHA_GROQ_API_KEYS, ...) to the secret's
    ARN. A list-valued setting holds its keys comma separated. Nothing here is written to
    state or a file by OpenTofu.
  EOT
  type        = map(string)
  default     = {}
}

variable "plain_settings" {
  description = "Settings that are not secrets (PA_SAKHA_AUTH_MODE=workos, PA_SAKHA_WORKOS_CLIENT_ID, ...)."
  type        = map(string)
  default     = {}
}

variable "log_days" {
  type    = number
  default = 30
}

variable "alarm_email" {
  type        = string
  default     = ""
  description = "Where alarms go (A-65). The address must confirm the subscription by email."
}
