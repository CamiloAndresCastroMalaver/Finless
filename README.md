# Finless: plataforma serverless para análisis de acciones

Plataforma en AWS que consulta cierres diarios y cotización intradía de cinco acciones (AAPL, MSFT, NVDA, JPM, KO), pronostica los próximos 5 días hábiles con **TimesFM 2.5** y los muestra en una página web.

**Universidad El Bosque · Facultad de Ingeniería**
Fundamentos de Computación en la Nube y Arquitectura Serverless · Período 2026-2
Docente: Jonathan Daniel Briceño Barrera

**Integrantes:** Alejandra Espitia Castrillón · Omar Alejandro Acosta Galindo · Juan David Guarnizo Martínez · Camilo Andrés Castro Malaver · Paula Valeria Buitrago Velandia

> La tendencia es orientativa y con fines académicos, basada en datos históricos. No es una recomendación de inversión.

---

## 1. Qué hace

| # | Funcionalidad | Cómo |
|---|---|---|
| F1 | Cierres diarios y cotización cada 10 min en horario de mercado | Alpha Vantage (cierres) y Finnhub (intradía), disparados por EventBridge Scheduler |
| F2 | Historial de ~100 días por acción (cierre, variación %, volumen) | DynamoDB |
| F3 | Pronóstico a 5 días hábiles: Sube / Baja y rango probable (p10–p90) | TimesFM 2.5 en una Lambda con imagen de contenedor |
| F4 | API pública en JSON con historial y predicción | Lambda Function URL (HTTPS + CORS) |
| F5 | Tabla de las 5 acciones y gráfico de historial junto al pronóstico | Página estática en S3 + Chart.js |

**Regla de tendencia:** "Sube" si la mediana (p50) del día 5 supera el último cierre; si no, "Baja".

**Fuera de alcance:** streaming/WebSocket, compra o venta de acciones, entrenamiento de modelos (se usa TimesFM tal cual), usuarios y login, más de 5 acciones, alertas al usuario.

---

## 2. Arquitectura

La solución se compone de dos partes que conviven en la misma cuenta y región (`us-east-2`):

| Parte | Herramienta | Qué crea |
|---|---|---|
| **Base** | CloudFormation (`cloudformation/template.yaml`) | Tabla DynamoDB, Lambda de ingesta diaria (Alpha Vantage, plan B de promedio móvil 5/20), Scheduler diario, Lambda API con Function URL + CORS, bucket S3 con la página |
| **Extensión** | Terraform (`terraform/`) | Repositorio ECR, Lambda `forecast` (TimesFM), Lambda `intraday` (Finnhub), 2 schedules, roles IAM mínimos, presupuesto en AWS Budgets |

Terraform **no crea ni modifica** nada de CloudFormation: lee la tabla existente con un `data source`. Un `terraform destroy` solo borra lo que Terraform creó.

### Flujo de consulta
```
Usuario → S3 (página) → Lambda API (Function URL) → DynamoDB
                                   └→ CloudWatch Logs
```

### Flujo automático
```
EventBridge Scheduler
  ├─ cada 10 min, lun–vie 9:30–16:00 NY → Lambda intraday (Finnhub)  → DynamoDB (registro LIVE)
  ├─ lun–vie 18:30 NY → Lambda ingesta (Alpha Vantage) → DynamoDB (cierres + PRED con promedio móvil)
  └─ lun–vie 19:00 NY → Lambda forecast (TimesFM, imagen en ECR) → DynamoDB (PRED con TimesFM)
```

La Lambda `forecast` corre **después** de la ingesta para sobrescribir el registro `PRED` con el pronóstico de TimesFM. Si TimesFM falla, la misma función calcula la tendencia con promedio móvil (plan B).

### Esquema de la tabla DynamoDB
Una sola tabla, llave de partición `symbol` y llave de orden `date`:

| `date` | Contenido |
|---|---|
| `AAAA-MM-DD` | Cierre diario: `close`, `volume`, `change_pct` |
| `PRED` | Predicción: `trend` (Sube/Baja), `model`, `last_close`, `last_date`, `ma5`, `ma20`, y con TimesFM también `p10`, `p50`, `p90`, `forecast_dates` |
| `LIVE` | Última cotización intradía: `price`, `open`, `high`, `low`, `prev_close`, `ts` |

### Stack tecnológico

| Capa | Tecnología |
|---|---|
| Lenguaje | Python 3.12 |
| Modelo | TimesFM 2.5 (200M) + PyTorch CPU |
| Datos | Finnhub (intradía) y Alpha Vantage (cierres), planes gratuitos |
| Disparador | EventBridge Scheduler |
| Cómputo | AWS Lambda (zip y contenedor) |
| Imagen | Docker + Amazon ECR |
| Base de datos | DynamoDB, modo provisionado |
| Exposición | Lambda Function URL + CORS |
| Frontend | S3 estático + HTML/JS + Chart.js |
| Monitoreo | CloudWatch Logs + AWS Budgets |
| Infraestructura como código | CloudFormation + Terraform |

---

## 3. Estructura del repositorio

```
Finless/
├── README.md
├── .gitignore
├── cloudformation/
│   └── template.yaml              # Infraestructura base (versión final desplegada)
├── frontend/
│   └── index.html                 # Página que se sube a S3
├── terraform/
│   ├── providers.tf  variables.tf  ecr.tf  iam.tf
│   ├── lambdas.tf  scheduler.tf  budgets.tf  outputs.tf
│   ├── terraform.tfvars.example   # Plantilla SIN llaves
│   └── .terraform.lock.hcl
├── lambdas/
│   ├── ingest/app.py              # Solo lectura: el código real está en template.yaml
│   ├── api/app.py                 # Solo lectura: el código real está en template.yaml
│   ├── intraday/app.py            # Se despliega con Terraform (zip)
│   └── forecast/                  # Se despliega con Terraform (contenedor)
│       ├── Dockerfile
│       └── app.py
├── scripts/
│   └── push_image.ps1             # Build y push de la imagen a ECR
└── docs/
    ├── presentacion.pdf
    ├── iam-policy-terraform.json
    └── capturas/                  # Logs, métricas, Budgets, apply
```

> **Importante:** `lambdas/ingest/app.py` y `lambdas/api/app.py` son una copia para lectura. Esas dos funciones se despliegan desde el código en línea (`ZipFile`) de `cloudformation/template.yaml`, que es la fuente de verdad. Si se cambian, hay que cambiarlas en la plantilla y actualizar el stack.

Mantener `terraform/`, `lambdas/` y `scripts/` al mismo nivel: Terraform y el script usan rutas relativas (`../lambdas/...`).

---

## 4. Requisitos previos

- Cuenta de AWS y usuario IAM con la política de `docs/iam-policy-terraform.json` (permisos mínimos, limitados a recursos `acciones-tf-*`).
- [AWS CLI](https://aws.amazon.com/cli/), [Terraform](https://developer.hashicorp.com/terraform/downloads) ≥ 1.6, [Docker Desktop](https://www.docker.com/products/docker-desktop/) y Git.
- Llave gratuita de **Finnhub** ([finnhub.io](https://finnhub.io)) y de **Alpha Vantage** ([alphavantage.co](https://www.alphavantage.co/support/#api-key)). Alpha Vantage solo la usa la plantilla de CloudFormation.
- Windows con PowerShell (los comandos de este README están escritos para PowerShell).

---

## 5. Despliegue

### 5.1 Base (CloudFormation)
Desplegar `cloudformation/template.yaml` con los parámetros `AlphaVantageKey` y `Symbols`. Luego ejecutar una vez la Lambda de ingesta para cargar los datos y subir `frontend/index.html` al bucket del stack (ver sección 7).

### 5.2 Extensión (Terraform)

**1. Credenciales** (nunca dentro del repo):
```powershell
aws configure --profile equipo
$env:AWS_PROFILE = "equipo"
aws sts get-caller-identity        # debe mostrar la cuenta 591312852170
```

**2. Variables:**
```powershell
cd terraform
Copy-Item terraform.tfvars.example terraform.tfvars
# editar terraform.tfvars con la llave de Finnhub y el correo para Budgets
```

**3. ECR primero** (la Lambda necesita que la imagen ya exista):
```powershell
terraform init
terraform validate
terraform plan  -target="aws_ecr_repository.forecast" -target="aws_ecr_lifecycle_policy.forecast"
terraform apply -target="aws_ecr_repository.forecast" -target="aws_ecr_lifecycle_policy.forecast"
```

**4. Imagen con TimesFM** (abrir Docker Desktop antes; tarda entre 10 y 40 minutos):
```powershell
cd ..
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\push_image.ps1
```

**5. Resto de la infraestructura** (el plan debe mostrar ~17 recursos a crear y ninguno a destruir):
```powershell
cd terraform
terraform plan
terraform apply
```

**6. Primera predicción:**
```powershell
aws lambda invoke --function-name acciones-tf-forecast --region us-east-2 --profile equipo --cli-read-timeout 400 salida.json
Get-Content salida.json
```
Debe responder algo como `{"AAPL": "Sube (TimesFM 2.5)", ...}`. Si dice `promedio movil 5/20`, TimesFM falló y está activo el plan B (revisar los logs).

### 5.3 Datos intradía en la página
La API de la plantilla debe devolver el registro `LIVE`. En la función `one` de `ApiFunction` debe existir:
```python
live = T.get_item(Key={'symbol': sym, 'date': 'LIVE'}).get('Item')
return {'symbol': sym, 'history': list(reversed(hist)), 'prediction': pred, 'live': live}
```
Después se actualiza el stack de CloudFormation con la plantilla modificada.

---

## 6. Advertencias de operación

- **La ingesta sobrescribe `PRED`.** La Lambda de ingesta (CloudFormation) escribe el promedio móvil en `PRED`. Si alguien la invoca a mano, la predicción vuelve al plan B hasta que corra `acciones-tf-forecast`. **Antes de una demo**, invocar la Lambda forecast y verificar que la columna "Modelo" diga `TimesFM 2.5`.
- **Intradía fuera de horario:** solo se guarda de lunes a viernes, 9:30–16:00 hora de Nueva York. Fuera de ese horario la columna aparece vacía; es normal.
- **Festivos de EE. UU.:** el Scheduler no los conoce. En esos días solo se repiten los datos existentes; no rompe nada.
- **Límites de las APIs gratuitas:** Alpha Vantage permite 25 llamadas al día (la ingesta usa 5 por corrida). No invocar en bucle. Finnhub permite 60 por minuto.
- **DynamoDB sin autoescalado:** si se supera la capacidad provisionada, rechaza peticiones en vez de cobrar. Es intencional.
- **Memoria de Lambda:** las cuentas nuevas suelen tener un tope de 3008 MB (la presentación decía 4 GB). TimesFM necesita ~1.5 GB, así que funciona igual. Si el despliegue falla por memoria, definir `forecast_memory = 2048` en `terraform.tfvars`.
- **Dockerfile:** instala TimesFM desde GitHub (`pip install git+https://...`). Si el paquete cambia, el build puede fallar; en ese caso fijar un commit o versión concreta.

---

## 7. Actualizar cambios

| Qué cambió | Cómo actualizar |
|---|---|
| Frontend | Subir a S3: `aws s3 cp frontend/index.html s3://NOMBRE_DEL_BUCKET/index.html --content-type "text/html; charset=utf-8" --region us-east-2 --profile equipo` y abrir con `Ctrl+F5`. El nombre del bucket es la salida `BucketName` del stack. |
| Lambdas de CloudFormation (ingest, api) | Editar `template.yaml` y actualizar el stack |
| Lambda `intraday` | Editar `lambdas/intraday/app.py` y `terraform apply` |
| Lambda `forecast` | Editar `lambdas/forecast/` y ejecutar `.\scripts\push_image.ps1` |
| Infraestructura Terraform | `terraform plan` y luego `terraform apply` |

---

## 8. Monitoreo (CloudWatch)

Todas las Lambdas escriben sus `print()` y errores en **CloudWatch Logs** automáticamente, porque sus roles incluyen `AWSLambdaBasicExecutionRole`.

**Dónde verlo:** consola de AWS → región **us-east-2** → CloudWatch → Logs → Log groups.

| Grupo | Contenido |
|---|---|
| `/aws/lambda/acciones-tf-forecast` | Resultado de TimesFM por acción |
| `/aws/lambda/acciones-tf-intraday` | Cada corrida de Finnhub o "fuera de horario de mercado" |
| `/aws/lambda/acciones-mvp-IngestFunction-...` | Ingesta de Alpha Vantage |
| `/aws/lambda/acciones-mvp-ApiFunction-...` | Peticiones a la API |

```powershell
aws logs tail /aws/lambda/acciones-tf-forecast --region us-east-2 --profile equipo --since 1h
```

**Métricas** (sin configurar nada): CloudWatch → Metrics → Lambda, o la pestaña *Monitor* de cada función (invocaciones, errores, duración).

**Pendiente / recomendado:**
- Los grupos de logs de CloudFormation guardan **sin vencimiento**. Limitarlos a 7 días: un `AWS::Logs::LogGroup` con `RetentionInDays: 7` por función en la plantilla, o `aws logs put-retention-policy`. Los de Terraform ya tienen 7 días.
- No hay alarmas. Se recomienda una por error en `forecast` y otra en `intraday`, con aviso por correo (entran en la capa gratuita de 10 alarmas).

---

## 9. Costos y controles

| Concepto | Costo esperado |
|---|---|
| ECR (imagen de ~1.5 GB) | ≈ $0.15/mes, el único cobro real |
| Lambdas, DynamoDB, API, S3, Scheduler | Dentro de la capa gratuita |
| **Total estimado** | **≈ $0.16/mes** |

Verificar el costo real en *Billing → Cost Explorer* (puede tardar hasta 24 h en reflejarse) y comparar con la estimación.

**Controles de gasto:**
- AWS Budgets con alerta a $1 por correo (`acciones-tf-presupuesto`).
- Concurrencia reservada de 2 en la Lambda API para limitar el abuso de la URL pública (en cuentas nuevas con límites bajos puede dejarse en 0).
- DynamoDB provisionado sin autoescalado.
- Política de ciclo de vida en ECR: conserva solo las 2 últimas imágenes.

**Cuentas nuevas:** AWS puede dar créditos con vencimiento en lugar de una capa gratuita ilimitada. Revisar *Billing → Free Tier* para saber cuántos créditos quedan y cuándo vencen.

---

## 10. Seguridad

- **Mínimo privilegio:** la política de `docs/iam-policy-terraform.json` limita al usuario de despliegue a recursos con prefijo `acciones-tf-*`.
- **Condición en `AttachRolePolicy`:** solo permite adjuntar `AWSLambdaBasicExecutionRole`. Sin ella, un usuario podría crear un rol, adjuntarle `AdministratorAccess` y escalar privilegios.
- **Condición en `PassRole`:** solo se pueden pasar roles a Lambda y Scheduler.
- **Límite que queda:** como el usuario puede crear roles con políticas propias (`PutRolePolicy`), aún existe una vía de escalada. Se cierra con un *permissions boundary* (mejora a estudiar).
- **Secretos:** las llaves de Finnhub y Alpha Vantage se pasan como variables de entorno de las Lambdas. Para un proyecto académico es suficiente; en producción irían en Secrets Manager o SSM Parameter Store.
- **Nunca subir al repositorio:** `terraform.tfvars`, archivos `.tfstate` (pueden contener las llaves en texto plano), la carpeta `.aws/` ni `salida.json`. Si una llave llegó a subirse, **regenerarla** en el proveedor: borrar el commit no la saca del historial.
- **Estado de Terraform:** el `terraform.tfstate` queda solo en el computador de quien desplegó. Si se pierde, Terraform no podrá actualizar ni destruir lo creado. Conservar una copia fuera del repositorio.

---

## 11. Limpieza

Para eliminar lo creado con Terraform (ECR con imágenes, Lambdas, schedules, roles y presupuesto):
```powershell
cd terraform
terraform destroy
```
La infraestructura de CloudFormation se elimina aparte, borrando el stack desde la consola (vaciar antes el bucket S3).

---
