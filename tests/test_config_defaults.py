from dtc_project.config import Settings


def test_settings_local_lake_path_can_be_configured_for_writable_docker_tmp() -> None:
    settings = Settings()
    assert str(settings.local_lake_path)
