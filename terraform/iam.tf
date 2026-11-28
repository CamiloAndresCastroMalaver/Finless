data "aws_dynamodb_table" "acciones" {
  name = var.table_name
}

data "aws_iam_policy_document" "assume_lambda" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

locals {
  roles = {
    intraday = ["dynamodb:PutItem"]
    forecast = ["dynamodb:Query", "dynamodb:PutItem"]
  }
}

resource "aws_iam_role" "lambda" {
  for_each           = local.roles
  name               = "acciones-tf-${each.key}-role"
  assume_role_policy = data.aws_iam_policy_document.assume_lambda.json
}

resource "aws_iam_role_policy_attachment" "logs" {
  for_each   = local.roles
  role       = aws_iam_role.lambda[each.key].name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_iam_role_policy" "ddb" {
  for_each = local.roles
  name     = "dynamodb"
  role     = aws_iam_role.lambda[each.key].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = each.value
      Resource = data.aws_dynamodb_table.acciones.arn
    }]
  })
}