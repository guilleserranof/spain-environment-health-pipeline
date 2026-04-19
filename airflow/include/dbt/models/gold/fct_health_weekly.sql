select
  {{ dbt_utils.generate_surrogate_key([
    'cast(week_start as ' ~ dbt.type_string() ~ ')',
    'health.geography'
  ]) }} as health_weekly_key,
  date_dim.date_key,
  geography_dim.health_geography_key,
  week_start,
  epi_year,
  epi_week,
  source_sheet,
  rate_metric_name,
  ira_cases,
  ira_rate
from {{ ref('silver_sivira_weekly') }} health
left join {{ ref('dim_date') }} date_dim
  on health.week_start = date_dim.date_day
left join {{ ref('dim_health_geography') }} geography_dim
  on health.geography = geography_dim.geography
