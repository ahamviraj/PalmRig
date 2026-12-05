"""Configuration schema and JSON persistence for PalmRig."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

from .camera import DEFAULT_SCRCPY_PATH

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "palmrig_config.json"


@dataclass(slots=True)
class ScrcpyConfig:
    """Configurable options for scrcpy Android camera streaming."""

    scrcpy_path: str = str(DEFAULT_SCRCPY_PATH)
    camera_facing: Literal["front", "back", "external"] = "front"
    camera_id: str | None = None
    camera_size: str | None = None
    camera_fps: int = 30
    extra_args: str = ""


@dataclass(slots=True)
class AppConfig:
    """Top-level application and GUI configuration."""

    source_mode: Literal["local", "scrcpy"] = "local"
    local_camera_index: int = 0
    mirror: bool = True
    max_hands: int = 2
    show_rig: bool = True
    show_hud: bool = True
    scrcpy: ScrcpyConfig = field(default_factory=ScrcpyConfig)


def load_config(path: Path = DEFAULT_CONFIG_PATH) -> AppConfig:
    """Load configuration from JSON, falling back to defaults if missing or invalid."""
    if not path.exists():
        return AppConfig()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        scrcpy_raw = raw.get("scrcpy", {})
        scrcpy_cfg = ScrcpyConfig(
            scrcpy_path=str(scrcpy_raw.get("scrcpy_path", str(DEFAULT_SCRCPY_PATH))),
            camera_facing=scrcpy_raw.get("camera_facing", "front"),
            camera_id=scrcpy_raw.get("camera_id") or None,
            camera_size=scrcpy_raw.get("camera_size") or None,
            camera_fps=int(scrcpy_raw.get("camera_fps", 30)),
            extra_args=str(scrcpy_raw.get("extra_args", "")),
        )
        return AppConfig(
            source_mode=raw.get("source_mode", "local"),
            local_camera_index=int(raw.get("local_camera_index", 0)),
            mirror=bool(raw.get("mirror", True)),
            max_hands=int(raw.get("max_hands", 2)),
            show_rig=bool(raw.get("show_rig", True)),
            show_hud=bool(raw.get("show_hud", True)),
            scrcpy=scrcpy_cfg,
        )
    except Exception:  # noqa: BLE001
        return AppConfig()


def save_config(cfg: AppConfig, path: Path = DEFAULT_CONFIG_PATH) -> Path:
    """Persist configuration to JSON."""
    path.write_text(json.dumps(asdict(cfg), indent=2), encoding="utf-8")
    return path
