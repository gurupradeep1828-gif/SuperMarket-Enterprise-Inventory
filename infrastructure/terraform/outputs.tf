output "cloudfront_domain" {
  value = aws_cloudfront_distribution.spa.domain_name
}

output "api_public_ip" {
  value = aws_instance.api.public_ip
}

output "rds_endpoint" {
  value     = aws_db_instance.postgres.endpoint
  sensitive = true
}
