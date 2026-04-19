from pathlib import Path


DBT_MODELS_DIR = Path("airflow/include/dbt/models")


def test_dbt_models_do_not_use_qualify() -> None:
    for model in DBT_MODELS_DIR.rglob("*.sql"):
        contents = model.read_text(encoding="utf-8").lower()
        assert "qualify " not in contents, f"{model} still uses QUALIFY, which breaks on postgres"


def test_dbt_models_do_not_use_bigquery_only_int64_or_string_casts() -> None:
    disallowed_tokens = (" as int64)", " as string)")

    for model in DBT_MODELS_DIR.rglob("*.sql"):
        contents = model.read_text(encoding="utf-8").lower()
        for token in disallowed_tokens:
            assert token not in contents, f"{model} still uses non-portable cast token {token!r}"
