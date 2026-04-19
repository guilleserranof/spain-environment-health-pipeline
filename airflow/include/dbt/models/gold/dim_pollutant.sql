select
  {{ dbt_utils.generate_surrogate_key(["cast(pollutant as " ~ dbt.type_string() ~ ")"]) }} as pollutant_key,
  cast(pollutant as {{ dbt.type_string() }}) as pollutant_code
from {{ ref('silver_air_quality_daily') }}
where pollutant is not null and cast(pollutant as {{ dbt.type_string() }}) != ''
group by 1, 2
