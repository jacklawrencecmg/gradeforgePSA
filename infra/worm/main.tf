terraform {
  required_version = ">= 1.5"
  required_providers {
    aws = {
      source = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}
variable "bucket_name" { type = string }
variable "retention_days" {
  type = number
  validation {
    condition = var.retention_days >= 1 && var.retention_days <= 36500 && floor(var.retention_days) == var.retention_days
    error_message = "Specify an integer retention period from 1 to 36500 days."
  }
}
variable "ingestion_trusted_role_arn" { type = string }
variable "inference_trusted_role_arn" { type = string }
variable "role_prefix" { type = string }

resource "aws_s3_bucket" "evidence" {
  bucket = var.bucket_name
  object_lock_enabled = true
  force_destroy = false
  lifecycle { prevent_destroy = true }
}
resource "aws_s3_bucket_versioning" "evidence" {
  bucket = aws_s3_bucket.evidence.id
  versioning_configuration { status = "Enabled" }
}
resource "aws_s3_bucket_object_lock_configuration" "evidence" {
  bucket = aws_s3_bucket.evidence.id
  depends_on = [aws_s3_bucket_versioning.evidence]
  rule {
    default_retention {
      mode = "COMPLIANCE"
      days = var.retention_days
    }
  }
  lifecycle { prevent_destroy = true }
}
resource "aws_s3_bucket_server_side_encryption_configuration" "evidence" {
  bucket = aws_s3_bucket.evidence.id
  rule {
    apply_server_side_encryption_by_default { sse_algorithm = "AES256" }
  }
}
resource "aws_s3_bucket_public_access_block" "evidence" {
  bucket = aws_s3_bucket.evidence.id
  block_public_acls = true
  block_public_policy = true
  ignore_public_acls = true
  restrict_public_buckets = true
}
resource "aws_s3_bucket_ownership_controls" "evidence" {
  bucket = aws_s3_bucket.evidence.id
  rule { object_ownership = "BucketOwnerEnforced" }
}
locals {
  object_arn = "${aws_s3_bucket.evidence.arn}/evidence/*"
  trusted = { ingestion = var.ingestion_trusted_role_arn, inference = var.inference_trusted_role_arn }
}
resource "aws_iam_role" "workload" {
  for_each = local.trusted
  name = "${var.role_prefix}-${each.key}"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "sts:AssumeRole", Principal = { AWS = each.value } }]
  })
  lifecycle {
    precondition {
      condition = var.ingestion_trusted_role_arn != var.inference_trusted_role_arn
      error_message = "Ingestion and inference must have distinct trusted principals."
    }
  }
}
resource "aws_iam_role_policy" "workload" {
  for_each = local.trusted
  role = aws_iam_role.workload[each.key].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat(
      [{ Effect = "Allow", Action = ["s3:GetObjectVersion","s3:GetObjectRetention"], Resource = local.object_arn }],
      each.key == "ingestion" ? [{ Effect = "Allow", Action = ["s3:PutObject","s3:PutObjectRetention"], Resource = local.object_arn }] : [],
      [{ Effect = "Deny", Action = ["s3:DeleteObject","s3:DeleteObjectVersion","s3:BypassGovernanceRetention","s3:PutObjectLegalHold","s3:PutBucket*","s3:DeleteBucket*"], Resource = [aws_s3_bucket.evidence.arn,local.object_arn] }],
      each.key == "inference" ? [{ Effect = "Deny", Action = ["s3:PutObject*"], Resource = local.object_arn }] : []
    )
  })
}
resource "aws_s3_bucket_policy" "evidence" {
  bucket = aws_s3_bucket.evidence.id
  depends_on = [aws_s3_bucket_public_access_block.evidence,aws_s3_bucket_object_lock_configuration.evidence]
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Sid = "RequireTLS", Effect = "Deny", Principal = "*", Action = "s3:*", Resource = [aws_s3_bucket.evidence.arn,"${aws_s3_bucket.evidence.arn}/*"], Condition = { Bool = { "aws:SecureTransport" = "false" } } },
      { Sid = "RequireCompliance", Effect = "Deny", Principal = "*", Action = ["s3:PutObject","s3:PutObjectRetention"], Resource = local.object_arn, Condition = { StringNotEquals = { "s3:object-lock-mode" = "COMPLIANCE" } } },
      { Sid = "MinimumRetention", Effect = "Deny", Principal = "*", Action = ["s3:PutObject","s3:PutObjectRetention"], Resource = local.object_arn, Condition = { NumericLessThan = { "s3:object-lock-remaining-retention-days" = var.retention_days } } },
      { Sid = "DenyEvidenceDeletion", Effect = "Deny", Principal = "*", Action = ["s3:DeleteObject","s3:DeleteObjectVersion"], Resource = local.object_arn },
      { Sid = "OnlyIngestionWrites", Effect = "Deny", Principal = "*", Action = ["s3:PutObject","s3:PutObjectRetention"], Resource = local.object_arn, Condition = { ArnNotEquals = { "aws:PrincipalArn" = aws_iam_role.workload["ingestion"].arn } } }
    ]
  })
}
output "bucket" { value = aws_s3_bucket.evidence.id }
output "ingestion_role_arn" { value = aws_iam_role.workload["ingestion"].arn }
output "inference_role_arn" { value = aws_iam_role.workload["inference"].arn }
