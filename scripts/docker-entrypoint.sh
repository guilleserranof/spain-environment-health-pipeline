#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -eq 0 ]; then
  exec python -m dtc_project.cli --help
fi

case "$1" in
  airflow|dbt|streamlit|python|bash|sh)
    exec "$@"
    ;;
  *)
    exec python -m dtc_project.cli "$@"
    ;;
esac
