with deduplicated as (
  {{
    dbt_utils.deduplicate(
      relation=source('bronze', 'bronze_sivira'),
      partition_by='cast(epi_year as ' ~ dbt.type_int() ~ '), cast(epi_week as ' ~ dbt.type_int() ~ '), geography',
      order_by='cast(ingestion_ts as timestamp) desc'
    )
  }}
),
typed as (
  select
    cast(epi_year as {{ dbt.type_int() }}) as epi_year,
    cast(epi_week as {{ dbt.type_int() }}) as epi_week,
    geography,
    {{ iso_week_start_from_parts('epi_year', 'epi_week') }} as data_date,
    {{ iso_week_start_from_parts('epi_year', 'epi_week') }} as week_start,
    source_sheet as raw_source_sheet,
    rate_metric_name as raw_rate_metric_name,
    cast(ira_cases as numeric) as ira_cases,
    cast(ira_rate as numeric) as ira_rate
  from deduplicated
)
select
  data_date,
  week_start,
  epi_year,
  epi_week,
  geography,
  coalesce(nullif(raw_source_sheet, ''), 'unknown') as source_sheet,
  coalesce(nullif(raw_rate_metric_name, ''), 'unknown') as rate_metric_name,
  ira_cases,
  ira_rate
from typed
