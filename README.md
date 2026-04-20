[![CI](https://github.com/guilleserranof/spain-environment-health-pipeline/actions/workflows/ci.yml/badge.svg)](https://github.com/guilleserranof/spain-environment-health-pipeline/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11-blue.svg)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)


# Spain Urban Air Quality, Weather, and Respiratory Surveillance Pipeline

End-to-end batch data engineering project which ingests Spanish urban air quality data, AEMET weather data, and ISCIII SiVIRA respiratory surveillance data; lands them in a data lake; loads them into a configurable warehouse; models them with dbt; and exposes a Streamlit dashboard. The idea is to prepare data for eventual ML predictions, being able to predict the evolution of respiratory burden over time across cities and epidemiological weeks, using environmental signals as explanatory features. To the best of our knowledge, no work has been done with a full cross between weather, air quality and historical respiratory surveillance data in Spain, so this project aims to offer the first step for better public-health initiatives or monitoring.

## Architecture

- Orchestration: Airflow
- Data lake: GCS in cloud, local filesystem for development
- Data warehouse: configurable `duckdb`, `postgres`, or `bigquery`
- Transformations: dbt
- Dashboard: Streamlit
- IaC: Terraform

The analytical grain is daily for environmental data. SiVIRA is joined at epidemiological week level and is used as contextual signal, not as daily city-level clinical incidence. The warehouse follows a medallion layout in BigQuery (`bronze`, `silver`, `gold`) and the curated presentation layer uses a Kimball-style dimensional model.

The air-quality layer is intentionally modeled with official municipal open-data feeds that publish historical and current updates. At the moment, the extractor supports Madrid, Barcelona, Valencia, Andalusia, Euskadi, Murcia, and Asturias (Gijón) with daily normalized output.

## Problem statement

Spanish cities publish environmental data through fragmented municipal, regional, and national channels. That makes it hard to inspect pollution pressure, weather conditions, and respiratory context in one place, especially when comparing cities or moving from a city-wide view to individual stations.

This project solves that by building a batch pipeline that:

- ingests validated urban air-quality measurements
- enriches them with weather context from AEMET
- overlays respiratory surveillance context from SiVIRA
- models the data into a reusable mart for dashboarding

The result is a reproducible dashboard that supports both executive briefing and exploratory analysis across cities, stations, pollutants, and time.

## Multi-city note

Air quality is currently ingested from:

- Madrid (`datos.madrid.es`, daily dataset with historical yearly resources plus rolling current resources)
- Barcelona (`opendata-ajuntament.barcelona.cat`, monthly resources with historical series and current updates)
- Andalusia SIVA (`juntadeandalucia.es`, daily province files with historical directories 2021+ and current-year updates; covers cities such as Sevilla, Málaga, Granada, Córdoba, Cádiz, Almería, Huelva and Jaén)
- Euskadi Open Data (`opendata.euskadi.eus`, yearly historical hourly files updated in current year; includes Bilbao, Donostia/San Sebastián, Vitoria-Gasteiz and additional Basque municipalities)
- Valencia Open Data (`mapas.valencia.es` / `opendata.vlci.valencia.es`, station daily series with long historical depth and current updates)
- Murcia SINQLAIR (`sinqlair.carm.es`, official station data endpoint with daily hourly series and historical queries by date/station)
- Asturias (Gijón Open Data) (`opendata.gijon.es`, current-year validated hourly station feed)

Both feeds are normalized to the same daily bronze schema (`station_id`, `pollutant`, `daily_avg_value`, `daily_max_value`, `valid_measurements`) before dbt transformations. Cities are only added when we can verify both conditions in the official source: historical depth and active updates.

At the moment:

- air-quality scope: Madrid + Barcelona + Valencia + major Andalusian cities + Euskadi + Murcia + Asturias (Gijón)
- AEMET scope: national
- SiVIRA scope: national weekly contextual signal

## SiVIRA note

The SiVIRA source changed workbook and sheet conventions over time. In the sample workbook from `2024W21`, the weekly national IRA rate appears in a sheet/column shaped like:

- sheet: `Tasa_IRA_AP_tempo`
- columns: `ano_semana`, `tasa_ira_pond`, `Temporada`

In the workbook from `2025W01`, the equivalent-looking weekly national series appears as:

- sheet: `tasa_iras_tempo_nac`
- columns: `ano_semana`, `tasa_iras_pond`, `tempo`

This project currently treats those two shapes as the same weekly contextual signal so the pipeline does not break across that transition. That is an implementation assumption, not a formally validated equivalence of metric definitions.

If you want stricter behavior in your own fork, two reasonable options are:

- keep the compatibility logic and document the assumption
- remove that mapping and skip weeks whose workbook does not match your chosen canonical sheet/metric

The ingestion CLI already supports partial execution and tolerant backfills, so you can skip SiVIRA without breaking the rest of the pipeline:

```bash
docker compose run --rm app ingest --mode backfill --start-date 2023-01-01 --end-date 2023-01-07 --sources air_quality,aemet
docker compose run --rm app ingest --mode backfill --start-date 2023-01-01 --end-date 2023-01-07 --sources air_quality,aemet,sivira --continue-on-error
```

The open-source runtime is connector-based:

- Local mode:
  - `local_fs + duckdb`
  - `local_fs + postgres`
- Cloud mode:
  - `gcs + bigquery`

The Docker setup uses a single project image for:

- one-shot app commands
- Airflow webserver/scheduler
- Streamlit dashboard

Stateful services such as warehouse Postgres run as separate containers in the same Docker network.

For faster local builds, cloud-specific Python extras are optional in Docker:

- `DTC_INSTALL_GCP_EXTRAS=false` for local DuckDB/Postgres workflows
- `DTC_INSTALL_GCP_EXTRAS=true` only when you want BigQuery/GCS support inside the image

## Repository layout

- `airflow/dags`: Airflow DAGs
- `airflow/include/dbt`: dbt project with `dbt_utils`, bronze/silver/gold layers, and Kimball models
- `dashboard`: Streamlit app
- `src/dtc_project`: ingestion and loading package
- `terraform`: GCP infrastructure
- `tests`: basic unit tests

## Backfill and incremental runs

The DAG `environment_health_pipeline` supports two modes via Airflow params:

- `daily_incremental`: ingests yesterday's partition
- `backfill`: ingests a full date range using `start_date` and `end_date`

Backfill is idempotent at object storage partition level. If a partition already exists and `overwrite=false`, the extractor skips rewriting that partition and the loader skips ingesting it again.

## Quick start

1. Copy `.env.example` to `.env`.
2. Choose a runtime profile.
   - For local DuckDB: keep `DTC_WAREHOUSE_BACKEND=duckdb` and `DTC_DBT_TARGET=duckdb`
   - For local Postgres: set `DTC_WAREHOUSE_BACKEND=postgres` and `DTC_DBT_TARGET=postgres`
   - For GCP/BigQuery: set `DTC_RUNTIME_MODE=cloud`, `DTC_STORAGE_BACKEND=gcs`, `DTC_WAREHOUSE_BACKEND=bigquery`, `DTC_DBT_TARGET=bigquery`, and `DTC_INSTALL_GCP_EXTRAS=true`
3. If you want to run the real AEMET extractor, set `DTC_AEMET_API_KEY` in `.env`.
4. Start the platform:

```bash
docker compose up airflow-init
docker compose up -d
```

5. Open Airflow at `http://localhost:8080` with `admin/admin`.
6. Trigger `environment_health_pipeline`:
   - For incremental runs, use default params.
   - For backfill, set:

```json
{
  "mode": "backfill",
  "start_date": "2024-01-01",
  "end_date": "2024-01-07",
  "overwrite": false
}
```

7. Open Streamlit at `http://localhost:8501`.

## Recommended local path

If you want the shortest reproducible path, use local Postgres in Docker.

1. Copy `.env.example` to `.env`.
2. Set at least:

```bash
DTC_RUNTIME_MODE=local
DTC_STORAGE_BACKEND=local
DTC_WAREHOUSE_BACKEND=postgres
DTC_DBT_TARGET=postgres
DTC_LOCAL_LAKE_PATH=/tmp/dtc-lake
DTC_POSTGRES_HOST=warehouse-postgres
DTC_POSTGRES_PORT=5432
DTC_POSTGRES_USER=postgres
DTC_POSTGRES_PASSWORD=postgres
DTC_POSTGRES_DB=dtc_project
DTC_POSTGRES_DSN=postgresql://postgres:postgres@warehouse-postgres:5432/dtc_project
DTC_AEMET_API_KEY=your-real-aemet-api-key
```

3. Run:

```bash
docker compose build --no-cache app dashboard
docker compose run --rm app ingest --mode backfill --start-date 2023-01-01 --end-date 2023-01-07 --sources air_quality,aemet,sivira --continue-on-error --run-dbt
docker compose up -d dashboard
```

4. Open:

- Streamlit: `http://localhost:8501`
- Airflow: `http://localhost:8080`
- Postgres from the host: `postgresql://postgres:postgres@localhost:5433/dtc_project`

## Cloud path with Docker (GCS + BigQuery)

Use this when validating the real cloud connector end-to-end.

1. Set cloud flags in `.env`:

```bash
DTC_RUNTIME_MODE=cloud
DTC_STORAGE_BACKEND=gcs
DTC_WAREHOUSE_BACKEND=bigquery
DTC_DBT_TARGET=bigquery
DTC_INSTALL_GCP_EXTRAS=true
DTC_GCP_PROJECT_ID=your-gcp-project
DTC_GCS_BUCKET=your-gcs-bucket
DTC_BQ_DATASET_BRONZE=environment_health_bronze
DTC_BQ_DATASET_SILVER=environment_health_silver
DTC_BQ_DATASET_GOLD=environment_health_gold
DTC_BQ_LOCATION=EU
```

2. Create a service-account key locally (JSON) with permissions for GCS object write/read and BigQuery dataset/table create+write.
3. Build with cloud extras:

```bash
docker compose build --no-cache app dashboard
```

4. Run ingest + dbt in one shot with credentials mounted into the container:

```bash
docker compose run --rm \
  -v "$PWD/.secrets/gcp-sa.json:/opt/airflow/.secrets/gcp-sa.json:ro" \
  -e GOOGLE_APPLICATION_CREDENTIALS=/opt/airflow/.secrets/gcp-sa.json \
  app ingest \
  --mode backfill \
  --start-date 2023-01-01 \
  --end-date 2023-01-07 \
  --sources air_quality,aemet,sivira \
  --continue-on-error \
  --run-dbt
```

5. Expected success criteria:

- no extractor errors for `air_quality` TLS, `aemet`, and `sivira`
- `dbt run` ends with `PASS=10`
- `dbt test` ends with `PASS=66`

## Docker usage

The main image exposes a small project CLI through the container entrypoint. Useful commands:

```bash
docker compose run --rm app demo-load
docker compose run --rm app ingest --mode daily_incremental
docker compose run --rm app ingest --mode backfill --start-date 2025-01-01 --end-date 2025-01-07 --dry-run
docker compose run --rm app ingest --mode backfill --start-date 2025-01-01 --end-date 2025-01-07
docker compose run --rm app ingest --mode backfill --start-date 2023-01-01 --end-date 2023-01-07 --sources air_quality,aemet
docker compose run --rm app ingest --mode backfill --start-date 2023-01-01 --end-date 2023-01-07 --sources air_quality,aemet,sivira --continue-on-error --run-dbt
docker compose run --rm app ingest --mode backfill --start-date 2025-01-01 --end-date 2025-01-07 --continue-on-error
docker compose run --rm app ingest --mode backfill --start-date 2025-01-01 --end-date 2025-01-07 --run-dbt
docker compose run --rm app dbt-deps
docker compose run --rm app dbt-run
docker compose run --rm app dbt-test
```

`dbt-run` and `dbt-test` bootstrap dependencies automatically (they run `dbt deps` first), so they work in fresh ephemeral containers without extra local setup.

Inside Docker, temporary demo files and dbt artifacts are written under `/tmp` so the `airflow` user does not need write access to bind-mounted source directories.
For the same reason, the default local lake path in Docker is `/tmp/dtc-lake`.

The `ingest` command executes the extractors and warehouse load path without needing to trigger Airflow manually. For backfills, it reuses the same extractor registry across the whole date range so yearly national air-quality payloads are only fetched once per process.

Helpful flags for backfills:

- `--dry-run`: list the partitions and sources that would be processed without writing lake or warehouse data
- `--sources air_quality,aemet`: run only a subset of configured extractors
- `--continue-on-error`: keep processing the remaining sources if one extractor fails
- `--run-dbt`: run `dbt deps`, `dbt run`, and `dbt test` after a successful ingest

For a Postgres-backed local run, keep these settings in `.env`:

```bash
DTC_WAREHOUSE_BACKEND=postgres
DTC_DBT_TARGET=postgres
DTC_POSTGRES_HOST=warehouse-postgres
DTC_POSTGRES_PORT=5432
```

Then start the warehouse and load demo data inside the Docker network:

```bash
docker compose up -d warehouse-postgres
docker compose run --rm app demo-load
docker compose run --rm app dbt-run
docker compose run --rm app dbt-test
docker compose up -d dashboard
```

To connect to the warehouse from your host machine, use port `5433`:

```bash
pgcli postgresql://postgres:postgres@localhost:5433/dtc_project
```

Useful inspection queries:

```sql
select table_schema, table_name
from information_schema.tables
where table_schema in ('bronze', 'silver', 'gold')
order by table_schema, table_name;

select count(*) from bronze.bronze_aemet;
select count(*) from silver.silver_sivira_weekly;
select count(*) from gold.mart_dashboard_tiles;
```

## Build optimization

The Docker image is optimized for local development:

- it reuses the official `apache/airflow` base image instead of reinstalling Airflow
- local dependencies are installed from [requirements-docker.txt]
- GCP extras are split into [requirements-cloud.txt] and only installed when `DTC_INSTALL_GCP_EXTRAS=true`
- `.dockerignore` excludes the virtualenv, dbt artifacts, local data, and caches from the build context

## Connector configuration

Main flags live in `.env`:

- `DTC_RUNTIME_MODE=local|cloud`
- `DTC_STORAGE_BACKEND=local|gcs`
- `DTC_WAREHOUSE_BACKEND=duckdb|postgres|bigquery`
- `DTC_DBT_TARGET=duckdb|postgres|bigquery`

Warehouse-specific settings:

- DuckDB:
  - `DTC_DUCKDB_PATH`
- Postgres:
  - `DTC_POSTGRES_HOST`
  - `DTC_POSTGRES_PORT`
  - `DTC_POSTGRES_USER`
  - `DTC_POSTGRES_PASSWORD`
  - `DTC_POSTGRES_DB`
  - `DTC_POSTGRES_DSN`
- BigQuery:
  - `DTC_GCP_PROJECT_ID`
  - `DTC_BQ_DATASET_BRONZE`
  - `DTC_BQ_DATASET_SILVER`
  - `DTC_BQ_DATASET_GOLD`

## Validation status

The end-to-end Docker workflow has been validated with real data for all supported backends:

- `duckdb`: ingest + `dbt run` + `dbt test`
- `postgres`: ingest + `dbt run` + `dbt test`
- `bigquery` (with `gcs` object store): ingest + `dbt run` + `dbt test`

Reference successful outcomes:

- `dbt run`: `PASS=10`
- `dbt test`: `PASS=66`

Expected behavior note:

- SiVIRA is weekly; for date windows where a daily partition has no SiVIRA rows, ingestion can still report only `air_quality`/`aemet` as loaded for that logical date while dbt remains successful.

## Professional-readiness checklist

This repository is intentionally structured to reflect production-minded practices expected in technical interviews:

- Reproducibility:
  - pinned dependencies for local and Docker flows
  - deterministic dbt models with explicit bronze/silver/gold boundaries
- Testability:
  - fast unit and integration tests (`55 passed`)
  - extractor tests do not depend on external local files
- Multi-environment support:
  - local mode (`local + duckdb|postgres`)
  - cloud mode (`gcs + bigquery`)
- Operational resilience:
  - partial source execution (`--sources`)
  - controlled tolerance mode (`--continue-on-error`)
  - idempotent backfills and overwrite control
- CI quality gate:
  - GitHub Actions workflow runs the full Python test suite on push/PR
- Security hygiene:
  - `.secrets/` excluded from git and Docker build context
  - credentials are mounted at runtime, not baked into images

## Current limitations and next priorities

- SiVIRA semantic continuity:
  weekly source-sheet compatibility is handled pragmatically across workbook changes; metric equivalence is an explicit assumption and should be validated with domain experts.
- AEMET rate limiting:
  retries and `Retry-After` are honored, but long historical backfills can still hit API throttling windows.
- Data contracts:
  typed normalization is implemented, but stricter formal contracts (column-level SLA and evolution policy) are still pending.
- Observability:
  basic logs exist, but a full metrics/alerting stack (freshness SLAs, load latency, extractor error rates) is not yet implemented.
- CI scope:
  Python tests are covered in CI; optional future enhancement is adding Docker image smoke tests per backend profile.

## Terraform

Provision base cloud resources:

```bash
cd terraform
terraform init
terraform apply \
  -var="project_id=your-project" \
  -var="gcs_bucket_name=your-bucket" \
  -var="bq_dataset_bronze=environment_health_bronze" \
  -var="bq_dataset_silver=environment_health_silver" \
  -var="bq_dataset_gold=environment_health_gold"
```

## dbt

dbt runs from inside the Airflow image and is executed by the DAG after raw tables are loaded. To run manually:

```bash
docker compose exec airflow-webserver dbt deps --project-dir /opt/airflow/include/dbt --profiles-dir /opt/airflow/include/dbt
docker compose exec airflow-webserver dbt run --project-dir /opt/airflow/include/dbt --profiles-dir /opt/airflow/include/dbt
docker compose exec airflow-webserver dbt test --project-dir /opt/airflow/include/dbt --profiles-dir /opt/airflow/include/dbt
```

The dbt package `dbt_utils` is pinned in [packages.yml] and is used for generic tests and surrogate keys.

## Warehouse design

- `bronze`: landed raw tables loaded from the pipeline
- `silver`: typed and deduplicated cleaned models
- `gold`: Kimball-style dimensions, fact tables, and dashboard mart

Gold currently includes `dim_date`, `dim_station`, `dim_pollutant`, `dim_health_geography`, `fct_environment_daily`, `fct_health_weekly`, and `mart_dashboard_tiles`.

For local development, you can load a small reproducible demo dataset into `bronze` before running dbt:

```bash
PYTHONPATH=src DTC_WAREHOUSE_BACKEND=duckdb DTC_DBT_TARGET=duckdb DTC_DUCKDB_PATH=./data/warehouse.duckdb ./.venv/bin/python -c "from dtc_project.demo import load_demo_data; print(load_demo_data())"
```

Then run dbt locally on DuckDB:

```bash
DTC_DBT_TARGET=duckdb DTC_WAREHOUSE_BACKEND=duckdb DTC_DUCKDB_PATH=./data/warehouse.duckdb ./.venv/bin/dbt run --project-dir airflow/include/dbt --profiles-dir airflow/include/dbt
DTC_DBT_TARGET=duckdb DTC_WAREHOUSE_BACKEND=duckdb DTC_DUCKDB_PATH=./data/warehouse.duckdb ./.venv/bin/dbt test --project-dir airflow/include/dbt --profiles-dir airflow/include/dbt
```

For local Postgres outside Docker, first make sure a database is reachable with the credentials from `.env`, then load demo data and run dbt:

```bash
PYTHONPATH=src DTC_WAREHOUSE_BACKEND=postgres DTC_DBT_TARGET=postgres DTC_POSTGRES_DSN=postgresql://postgres:postgres@localhost:5433/dtc_project ./.venv/bin/python -c "from dtc_project.demo import load_demo_data; print(load_demo_data())"
DTC_DBT_TARGET=postgres DTC_WAREHOUSE_BACKEND=postgres DTC_POSTGRES_HOST=localhost DTC_POSTGRES_PORT=5433 DTC_POSTGRES_USER=postgres DTC_POSTGRES_PASSWORD=postgres DTC_POSTGRES_DB=dtc_project ./.venv/bin/dbt run --project-dir airflow/include/dbt --profiles-dir airflow/include/dbt
DTC_DBT_TARGET=postgres DTC_WAREHOUSE_BACKEND=postgres DTC_POSTGRES_HOST=localhost DTC_POSTGRES_PORT=5433 DTC_POSTGRES_USER=postgres DTC_POSTGRES_PASSWORD=postgres DTC_POSTGRES_DB=dtc_project ./.venv/bin/dbt test --project-dir airflow/include/dbt --profiles-dir airflow/include/dbt
```

## Tests

```bash
./.venv/bin/python -m pytest tests
```

The core package is designed for red-green TDD:

- parser behavior is tested with local fixtures
- storage and pipeline orchestration use fakes for fast unit tests
- Airflow uses smoke tests rather than live scheduler execution

## Troubleshooting

- `connection refused` when connecting to Postgres from the host:
  use `localhost:5433`, not `5432`
- `401` from AEMET:
  check that `DTC_AEMET_API_KEY` in `.env` is a real key and not `replace-me`
- `429 Too Many Requests` from AEMET:
  the extractor retries with exponential backoff (and honors `Retry-After` when present). If the limit persists, rerun later or shorten the backfill window; error messages are sanitized and do not include the API key.
- TLS errors when querying air-quality portals:
  if you run outside Docker and your host trust store is incomplete, set `DTC_MITECO_CA_BUNDLE`; only as a last resort use `DTC_MITECO_ALLOW_INSECURE_TLS=true`
- SiVIRA workbook shape changes:
  run `docker compose run --rm app inspect-sivira --date 2025-01-06`
- Docker permission issues writing local lake or dbt artifacts:
  keep `DTC_LOCAL_LAKE_PATH=/tmp/dtc-lake`; dbt artifacts are already redirected to `/tmp/dbt`
- Existing bronze rows missing newer traceability fields:
  current dbt models coalesce missing SiVIRA tracing values to `unknown` so older raw rows do not break tests

## Important notes

- Air-quality extraction is normalized from official municipal feeds currently validated for Madrid, Barcelona, Valencia, Andalusia, Euskadi, Murcia, and Asturias (Gijón).
- AEMET extraction requires a valid OpenData API key.
- SiVIRA is weekly and should be interpreted as epidemiological context.
- The source extractors are modular so the project can later evolve toward feature engineering or ML prediction workflows.
