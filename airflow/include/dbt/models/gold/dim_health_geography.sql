select
  {{ dbt_utils.generate_surrogate_key(['geography']) }} as health_geography_key,
  geography
from {{ ref('silver_sivira_weekly') }}
where geography is not null and geography != ''
group by 1, 2
