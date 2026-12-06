# AWS Deployment Architecture & Monthly Cost Estimate

> [!IMPORTANT]
> **No paid AWS resources have been provisioned.** Per project governance, explicit user authorization is required before running `terraform apply`.

## Architecture Summary

- **Frontend:** React + Vite production bundle uploaded to private **Amazon S3** and served globally over HTTPS via **Amazon CloudFront** with Origin Access Control (OAC) and SPA fallback routing (`403/404 -> /index.html`).
- **Backend:** Dockerized FastAPI (`backend/Dockerfile`) deployed on **Amazon EC2** behind Nginx/Caddy TLS reverse proxy, enforcing IMDSv2 and IAM least-privilege access to Secrets Manager and CloudWatch.
- **Database:** **Amazon RDS PostgreSQL 16** placed in private VPC subnets (`publicly_accessible = false`), KMS encrypted at rest, `rds.force_ssl = 1` TLS enforced, 14-day automated backups, plus **AWS Backup** daily vault retention (35 days).

## Estimated Monthly AWS Cost (ap-south-1 / us-east-1 Reference)

| Service | Sizing / Usage | Estimated Monthly USD |
|---|---|---|
| Amazon EC2 (`t3.medium`, On-Demand) | 1x API host, 2 vCPU, 4 GB RAM | ~\$30–\$34 |
| Amazon RDS PostgreSQL (`db.t4g.medium`, Single-AZ + 50 GB gp3) | 2 vCPU, 4 GB RAM, automated backups | ~\$55–\$65 |
| Amazon S3 + CloudFront | SPA static assets + 50 GB egress | ~\$3–\$8 |
| AWS Secrets Manager + CloudWatch + AWS Backup | 1 secret + 10 GB logs + snapshots | ~\$5–\$12 |
| **Total Estimated Baseline** | | **~\$93–\$119 / month** |

*(Multi-AZ RDS for high availability roughly doubles the RDS line item to ~\$110–\$130/month.)*

## Deployment Steps (Once Authorized)

1. Build frontend: `cd frontend && npm ci && npm run build` and sync `dist/` to the S3 bucket.
2. Configure `infrastructure/terraform/terraform.tfvars` with `ec2_ami_id` and `aws_region`.
3. Run `terraform init && terraform plan && terraform apply` inside `infrastructure/terraform/`.
4. On EC2, pull/build the backend container, configure secrets from AWS Secrets Manager, and run `alembic upgrade head`.
5. Test database backup and restoration using `scripts/backup_postgres.sh` and `scripts/restore_postgres.sh` against a staging RDS snapshot before go-live.
