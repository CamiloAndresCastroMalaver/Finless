variable "region" {
  type    = string
  default = "us-east-2"
}

variable "account_id" {
  type    = string
  default = "591312852170"
}

variable "table_name" {
  type    = string
  default = "acciones-mvp-AccionesTable-141C30XM36JRX"
}

variable "symbols" {
  type    = list(string)
  default = ["AAPL", "MSFT", "NVDA", "JPM", "KO"]
}

variable "finnhub_api_key" {
  type      = string
  sensitive = true
}

variable "budget_email" {
  type = string
}

variable "forecast_memory" {
  type    = number
  default = 3008
}

variable "forecast_timeout" {
  type    = number
  default = 300
}

variable "image_tag" {
  type    = string
  default = "latest"
}