resource "aws_ecr_repository" "forecast" {
  name                 = "acciones-tf-forecast"
  image_tag_mutability = "MUTABLE"
  force_delete         = true
}

resource "aws_ecr_lifecycle_policy" "forecast" {
  repository = aws_ecr_repository.forecast.name
  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Conservar solo 2 imagenes"
      selection = {
        tagStatus   = "any"
        countType   = "imageCountMoreThan"
        countNumber = 2
      }
      action = { type = "expire" }
    }]
  })
}