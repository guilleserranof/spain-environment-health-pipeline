with deduplicated as (
  {{
    dbt_utils.deduplicate(
      relation=source('bronze', 'bronze_aemet'),
      partition_by='cast(data_date as date), station_id',
      order_by='cast(ingestion_ts as timestamp) desc'
    )
  }}
)
select
  cast(data_date as date) as data_date,
  station_id,
  station_name,
  province,
  cast(mean_temperature_c as numeric) as mean_temperature_c,
  cast(min_temperature_c as numeric) as min_temperature_c,
  cast(max_temperature_c as numeric) as max_temperature_c,
  cast(precipitation_mm as numeric) as precipitation_mm,
  cast(wind_speed_ms as numeric) as wind_speed_ms
from deduplicated
