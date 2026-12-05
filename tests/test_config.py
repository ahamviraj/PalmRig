"""Tests for configuration persistence and GUI instantiation."""

from pathlib import Path

from palmrig.config import AppConfig, ScrcpyConfig, load_config, save_config


def test_config_roundtrip(tmp_path: Path) -> None:
    cfg_file = tmp_path / "palmrig_config.json"
    original = AppConfig(
        source_mode="scrcpy",
        local_camera_index=1,
        mirror=False,
        max_hands=1,
        show_rig=False,
        scrcpy=ScrcpyConfig(
            scrcpy_path="C:/custom/scrcpy.exe",
            camera_facing="back",
            camera_id="0",
            camera_size="1920x1080",
            camera_fps=60,
            extra_args="--camera-torch",
        ),
    )
    save_config(original, cfg_file)
    loaded = load_config(cfg_file)
    assert loaded == original


def test_load_missing_config_returns_defaults(tmp_path: Path) -> None:
    loaded = load_config(tmp_path / "nonexistent.json")
    assert loaded.source_mode == "local"
    assert loaded.scrcpy.camera_facing == "front"
