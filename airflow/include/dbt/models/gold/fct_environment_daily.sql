with base as (
  select
    air.data_date,
    air.station_id as air_station_id,
    air.source_system as air_source_system,
    air.city as air_city,
    air.province as air_province,
    air.pollutant,
    air.daily_avg_value,
    air.daily_max_value,
    air.valid_measurements,
    weather.station_id as weather_station_id,
    weather.mean_temperature_c,
    weather.min_temperature_c,
    weather.max_temperature_c,
    weather.precipitation_mm,
    weather.wind_speed_ms,
    {{ week_start('air.data_date') }} as week_start,
    row_number() over (
      partition by air.data_date, air.station_id, air.source_system, air.pollutant
      order by weather.station_id
    ) as weather_rank
  from {{ ref('silver_air_quality_daily') }} air
  left join {{ ref('silver_aemet_daily') }} weather
    on air.data_date = weather.data_date
   and lower(coalesce(air.province, '')) = lower(coalesce(weather.province, ''))
),
base_deduplicated as (
  select *
  from base
  where weather_rank = 1
),
health as (
  select
    week_start,
    geography,
    ira_cases,
    ira_rate
  from {{ ref('silver_sivira_weekly') }}
  where lower(geography) = 'national'
)
select
  {{ dbt_utils.generate_surrogate_key([
    'cast(base_deduplicated.data_date as ' ~ dbt.type_string() ~ ')',
    'base_deduplicated.air_station_id',
    'base_deduplicated.air_source_system',
    'cast(base_deduplicated.pollutant as ' ~ dbt.type_string() ~ ')'
  ]) }} as environment_daily_key,
  date_dim.date_key,
  station_dim.station_key,
  pollutant_dim.pollutant_key,
  geography_dim.health_geography_key,
  base_deduplicated.data_date as date,
  base_deduplicated.week_start,
  base_deduplicated.daily_avg_value,
  base_deduplicated.daily_max_value,
  base_deduplicated.valid_measurements,
  base_deduplicated.mean_temperature_c,
  base_deduplicated.min_temperature_c,
  base_deduplicated.max_temperature_c,
  base_deduplicated.precipitation_mm,
  base_deduplicated.wind_speed_ms,
  health.ira_cases,
  health.ira_rate
from base_deduplicated
left join health
  on base_deduplicated.week_start = health.week_start
left join {{ ref('dim_date') }} date_dim
  on base_deduplicated.data_date = date_dim.date_day
left join {{ ref('dim_station') }} station_dim
  on base_deduplicated.air_station_id = station_dim.station_id
 and station_dim.source_system = base_deduplicated.air_source_system
left join {{ ref('dim_pollutant') }} pollutant_dim
  on cast(base_deduplicated.pollutant as {{ dbt.type_string() }}) = pollutant_dim.pollutant_code
left join {{ ref('dim_health_geography') }} geography_dim
  on coalesce(health.geography, 'national') = geography_dim.geography
