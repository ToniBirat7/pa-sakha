# Sealed blobs (documents.BlobStore): uploaded files, and the records that a person's
# deletion happened, which a restored backup is checked against. A task's own disk is lost
# at each deploy, so the API refuses to start in staging or production without this bucket.
resource "aws_s3_bucket" "blobs" {
  bucket = "${local.name}-blobs-${data.aws_caller_identity.here.account_id}"
  # Deleting a person's data is the app's job; a bucket with blobs in it is not destroyed here.
  force_destroy = false
}

resource "aws_s3_bucket_public_access_block" "blobs" {
  bucket                  = aws_s3_bucket.blobs.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "blobs" {
  bucket = aws_s3_bucket.blobs.id

  rule {
    bucket_key_enabled = true

    apply_server_side_encryption_by_default {
      sse_algorithm     = "aws:kms"
      kms_master_key_id = aws_kms_key.storage.arn
    }
  }
}

data "aws_iam_policy_document" "blobs_tls_only" {
  statement {
    sid       = "TlsOnly"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.blobs.arn, "${aws_s3_bucket.blobs.arn}/*"]

    principals {
      type        = "*"
      identifiers = ["*"]
    }

    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_s3_bucket_policy" "blobs" {
  bucket     = aws_s3_bucket.blobs.id
  policy     = data.aws_iam_policy_document.blobs_tls_only.json
  depends_on = [aws_s3_bucket_public_access_block.blobs]
}

# The records of what a person deleted (`erased/`, `undone/`) are kept 35 days, longer than any
# backup, and pruned when the next one is written (docs/architecture/after-a-restore.md). A
# quiet month writes none, so this rule is the backstop: one day more than the app keeps them.
# Uploaded files are not touched here; the app deletes those with the person's own deletion.
resource "aws_s3_bucket_lifecycle_configuration" "blobs" {
  bucket = aws_s3_bucket.blobs.id

  rule {
    id     = "erased-records"
    status = "Enabled"

    filter {
      prefix = "erased/"
    }

    expiration {
      days = 36
    }
  }

  rule {
    id     = "undone-notes"
    status = "Enabled"

    filter {
      prefix = "undone/"
    }

    expiration {
      days = 36
    }
  }
}
