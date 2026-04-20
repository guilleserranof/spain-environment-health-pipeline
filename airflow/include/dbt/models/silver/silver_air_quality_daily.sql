with deduplicated as (
  {{
    dbt_utils.deduplicate(
      relation=source('bronze', 'bronze_air_quality'),
      partition_by='cast(data_date as date), station_id, source_system, pollutant',
      order_by='cast(ingestion_ts as timestamp) desc'
    )
  }}
)
select
  cast(data_date as date) as data_date,
  station_id,
  coalesce(nullif(station_name, ''), station_id) as station_name,
  coalesce(nullif(city, ''), 'unknown') as city,
  coalesce(nullif(province, ''), 'unknown') as province,
  pollutant,
  case
    when cast(daily_avg_value as numeric) < 0 then cast(0 as numeric)
    else cast(daily_avg_value as numeric)
  end as daily_avg_value,
  case
    when cast(daily_max_value as numeric) < 0 then cast(0 as numeric)
    else cast(daily_max_value as numeric)
  end as daily_max_value,
  cast(valid_measurements as {{ dbt.type_int() }}) as valid_measurements,
  station_code,
  province_code,
  municipality_code,
  sampling_point,
  coalesce(nullif(source_system, ''), 'air_quality') as source_system
from deduplicated
