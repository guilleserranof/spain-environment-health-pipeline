{% macro week_start(date_expression) -%}
  {{ return(adapter.dispatch('week_start', 'environment_health')(date_expression)) }}
{%- endmacro %}

{% macro default__week_start(date_expression) -%}
  cast(date_trunc('week', {{ date_expression }}) as date)
{%- endmacro %}

{% macro bigquery__week_start(date_expression) -%}
  date_sub({{ date_expression }}, interval extract(dayofweek from {{ date_expression }}) - 2 day)
{%- endmacro %}


{% macro iso_week_number(date_expression) -%}
  {{ return(adapter.dispatch('iso_week_number', 'environment_health')(date_expression)) }}
{%- endmacro %}

{% macro default__iso_week_number(date_expression) -%}
  extract(week from {{ date_expression }})
{%- endmacro %}

{% macro bigquery__iso_week_number(date_expression) -%}
  extract(isoweek from {{ date_expression }})
{%- endmacro %}


{% macro day_of_week_number(date_expression) -%}
  {{ return(adapter.dispatch('day_of_week_number', 'environment_health')(date_expression)) }}
{%- endmacro %}

{% macro default__day_of_week_number(date_expression) -%}
  extract(isodow from {{ date_expression }})
{%- endmacro %}

{% macro duckdb__day_of_week_number(date_expression) -%}
  cast(strftime({{ date_expression }}, '%u') as integer)
{%- endmacro %}

{% macro bigquery__day_of_week_number(date_expression) -%}
  extract(dayofweek from {{ date_expression }})
{%- endmacro %}


{% macro iso_week_start_from_parts(year_expression, week_expression) -%}
  {{ return(adapter.dispatch('iso_week_start_from_parts', 'environment_health')(year_expression, week_expression)) }}
{%- endmacro %}

{% macro default__iso_week_start_from_parts(year_expression, week_expression) -%}
  to_date(
    cast({{ year_expression }} as {{ dbt.type_string() }}) || '-' ||
    lpad(cast({{ week_expression }} as {{ dbt.type_string() }}), 2, '0') || '-1',
    'IYYY-IW-ID'
  )
{%- endmacro %}

{% macro duckdb__iso_week_start_from_parts(year_expression, week_expression) -%}
  cast(
    strptime(
      cast({{ year_expression }} as {{ dbt.type_string() }}) || '-' ||
      lpad(cast({{ week_expression }} as {{ dbt.type_string() }}), 2, '0') || '-1',
      '%G-%V-%u'
    ) as date
  )
{%- endmacro %}

{% macro bigquery__iso_week_start_from_parts(year_expression, week_expression) -%}
  parse_date(
    '%G-%V-%u',
    concat(
      cast({{ year_expression }} as string),
      '-',
      lpad(cast({{ week_expression }} as string), 2, '0'),
      '-1'
    )
  )
{%- endmacro %}
