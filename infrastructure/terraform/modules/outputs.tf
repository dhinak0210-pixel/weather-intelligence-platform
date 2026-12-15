output "vpc_id" {
  value = aws_vpc.main.id
}

output "data_lake_bucket" {
  value = aws_s3_bucket.data_lake.id
}

output "ecs_cluster_name" {
  value = aws_ecs_cluster.main.name
}

output "ecs_service_name" {
  value = aws_ecs_service.api.name
}

output "rds_endpoint" {
  value = aws_db_instance.warehouse.address
}
