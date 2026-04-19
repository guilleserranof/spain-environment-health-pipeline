select
  fact.date,
  station.station_id,
  station.station_name,
  station.city,
  station.province,
  station.source_system,
  pollutant.pollutant_code as pollutant,
  fact.daily_avg_value,
  fact.daily_max_value,
  fact.valid_measurements,
  fact.mean_temperature_c,
  fact.precipitation_mm,
  fact.ira_rate,
  case
    when fact.daily_avg_value >= 100 then 'very_high'
    when fact.daily_avg_value >= 50 then 'high'
    when fact.daily_avg_value >= 25 then 'moderate'
    else 'low'
  end as pollution_category
from {{ ref('fct_environment_daily') }} fact
left join {{ ref('dim_station') }} station
  on fact.station_key = station.station_key
left join {{ ref('dim_pollutant') }} pollutant
  on fact.pollutant_key = pollutant.pollutant_key
