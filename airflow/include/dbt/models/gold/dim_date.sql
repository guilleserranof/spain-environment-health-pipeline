with dates as (
  select data_date as date_day from {{ ref('silver_air_quality_daily') }}
  union distinct
  select data_date as date_day from {{ ref('silver_aemet_daily') }}
  union distinct
  select week_start as date_day from {{ ref('silver_sivira_weekly') }}
)
select
  {{ dbt_utils.generate_surrogate_key(['cast(date_day as ' ~ dbt.type_string() ~ ')']) }} as date_key,
  date_day,
  extract(year from date_day) as year_number,
  extract(month from date_day) as month_number,
  extract(day from date_day) as day_of_month,
  {{ iso_week_number('date_day') }} as iso_week_number,
  {{ day_of_week_number('date_day') }} as day_of_week_number
from dates
