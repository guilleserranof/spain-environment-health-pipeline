with stations as (
  select
    station_id,
    station_code,
    province_code,
    municipality_code,
    sampling_point,
    station_name,
    city,
    province,
    source_system
  from {{ ref('silver_air_quality_daily') }}
  union distinct
  select
    station_id,
    null as station_code,
    null as province_code,
    null as municipality_code,
    null as sampling_point,
    station_name,
    null as city,
    province,
    'aemet' as source_system
  from {{ ref('silver_aemet_daily') }}
)
select
  {{ dbt_utils.generate_surrogate_key(['station_id', 'source_system']) }} as station_key,
  station_id,
  source_system,
  max(station_name) as station_name,
  max(city) as city,
  max(province) as province,
  max(station_code) as station_code,
  max(province_code) as province_code,
  max(municipality_code) as municipality_code,
  max(sampling_point) as sampling_point
from stations
where station_id is not null and station_id != ''
group by 1, 2, 3
