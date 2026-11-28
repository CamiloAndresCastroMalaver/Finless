$ErrorActionPreference = "Stop"
$region = "us-east-2"
$raiz = Split-Path $PSScriptRoot -Parent

function Revisar($paso) {
    if ($LASTEXITCODE -ne 0) { throw "Fallo: $paso (codigo $LASTEXITCODE)" }
}

Push-Location (Join-Path $raiz "terraform")
$repo = (terraform output -raw ecr_repo_url).Trim()
Revisar "terraform output"
Pop-Location

$registry = $repo.Split("/")[0]
$pw = (aws ecr get-login-password --region $region).Trim()
Revisar "get-login-password"
docker login --username AWS --password $pw $registry
Revisar "docker login"

Push-Location (Join-Path $raiz "lambdas\forecast")
docker buildx build --platform linux/amd64 --provenance=false --sbom=false --load -t "${repo}:latest" .
Revisar "docker build"
docker push "${repo}:latest"
Revisar "docker push"
Pop-Location

$ErrorActionPreference = "Continue"
aws lambda get-function --function-name acciones-tf-forecast --region $region *> $null
if ($LASTEXITCODE -eq 0) {
    aws lambda update-function-code --function-name acciones-tf-forecast --image-uri "${repo}:latest" --region $region | Out-Null
    Write-Host "Lambda actualizada con la nueva imagen"
}