# GemGradeIQ evidence infrastructure

This module is not deployed. Do not apply until retention, account, region, costs and workload trust are approved. Compliance retention cannot be shortened for locked versions, even by administrators.

Required variables: bucket_name, retention_days, role_prefix, ingestion_trusted_role_arn, inference_trusted_role_arn. Supply distinct existing workload principals. Configure AWS region and credentials externally. Do not commit credentials or Terraform state.

Offline validation:
```sh
terraform fmt -check -recursive
terraform init -backend=false
terraform validate
```

An authenticated plan is a separate review step. Do not apply automatically. The application must use separate assumed-role sessions, pin bucket and object version in each manifest, and reject local fallback in production. Explicit COMPLIANCE retention headers are required. Allow a margin above the configured minimum retention to account for request latency and service rounding.

Before deployment, verify effective IAM policies including inherited permissions, trust policies, bucket policy, retention condition keys, and encryption. Test denied inference writes, denied deletion, denied short retention, version-pinned reads and locked-object replacement resistance in an approved test environment. The bucket policy denies deletion even after retention expires; a separately approved policy change is necessary for eventual disposal. No automatic expiration is configured.

AES256 uses S3-managed encryption; customer-managed KMS keys are not configured. No cloud resources are created by this repository commit.
