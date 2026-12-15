from rtkcaster.config import (
    DEFAULT_CONFIG,
    deep_merge,
    generated_config,
    load_config,
    write_config,
)


def test_deep_merge_preserves_nested_defaults():
    result = deep_merge(
        DEFAULT_CONFIG,
        {"ntrip": {"port": 2201}},
    )
    assert result["ntrip"]["port"] == 2201
    assert result["ntrip"]["mountpoint"] == "RTKBASE"


def test_generated_config_has_non_default_secrets():
    cfg = generated_config()
    assert cfg["ntrip"]["password"] != "CHANGE_ME"
    assert cfg["web"]["password"] != "CHANGE_ME"


def test_environment_secret_override(tmp_path, monkeypatch):
    cfg = generated_config()
    path = tmp_path / "config.json"
    write_config(path, cfg)

    monkeypatch.setenv(
        "RTKCASTER_NTRIP_PASSWORD",
        "from-env",
    )

    loaded = load_config(path)
    assert loaded["ntrip"]["password"] == "from-env"
