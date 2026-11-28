locals {
  fn_names = {
    intraday = "acciones-tf-intraday"
    forecast = "acciones-tf-forecast"
  }
  symbols_csv = join(",", var.symbols)
}

resource "aws_cloudwatch_log_group" "lambda" {
  for_each          = local.fn_names
  name              = "/aws/lambda/${each.value}"
  retention_in_days = 7
}

data "archive_file" "intraday" {
  type        = "zip"
  source_dir  = "${path.module}/../lambdas/intraday"
  output_path = "${path.module}/build/intraday.zip"
}

resource "aws_lambda_function" "intraday" {
  function_name    = local.fn_names.intraday
  role             = aws_iam_role.lambda["intraday"].arn
  runtime          = "python3.12"
  handler          = "app.handler"
  filename         = data.archive_file.intraday.output_path
  source_code_hash = data.archive_file.intraday.output_base64sha256
  memory_size      = 128
  timeout          = 30

  environment {
    variables = {
      SYMBOLS         = local.symbols_csv
      TABLE           = var.table_name
      FINNHUB_API_KEY = var.finnhub_api_key
    }
  }

  depends_on = [aws_cloudwatch_log_group.lambda]
}

resource "aws_lambda_function" "forecast" {
  function_name = local.fn_names.forecast
  role          = aws_iam_role.lambda["forecast"].arn
  package_type  = "Image"
  image_uri     = "${aws_ecr_repository.forecast.repository_url}:${var.image_tag}"
  memory_size   = var.forecast_memory
  timeout       = var.forecast_timeout

  environment {
    variables = {
      SYMBOLS = local.symbols_csv
      TABLE   = var.table_name
    }
  }

  depends_on = [aws_cloudwatch_log_group.lambda]
}