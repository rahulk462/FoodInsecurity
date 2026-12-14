"""Project paths and configuration.

The crop is a parameter everywhere: call ``load_crop("corn")`` (or pass
``--crop`` on the command line) instead of hard-coding crop details.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = PROJECT_ROOT / "config"
DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
MANUAL_DIR = DATA_DIR / "manual"
DOCS_DIR = PROJECT_ROOT / "docs"


@lru_cache(maxsize=None)
def _read_yaml(name: str) -> dict[str, Any]:
    with open(CONFIG_DIR / name, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def settings() -> dict[str, Any]:
    """Project-wide settings from config/settings.yaml."""
    return _read_yaml("settings.yaml")


def available_crops() -> list[str]:
    return sorted(_read_yaml("crops.yaml"))


@dataclass(frozen=True)
class Crop:
    key: str
    display_name: str
    status: str
    trials_source: str | None
    nass: dict[str, Any]
    agronomy: dict[str, float]

    @property
    def raw_dir(self) -> Path:
        """Crop-specific raw data folder (trial data, NASS pulls)."""
        return RAW_DIR / self.key

    @property
    def processed_dir(self) -> Path:
        return PROCESSED_DIR / self.key


def load_crop(key: str) -> Crop:
    crops = _read_yaml("crops.yaml")
    if key not in crops:
        raise KeyError(f"Unknown crop '{key}'. Options: {', '.join(sorted(crops))}")
    c = crops[key]
    return Crop(
        key=key,
        display_name=c["display_name"],
        status=c.get("status", "active"),
        trials_source=(c.get("trials") or {}).get("source"),
        nass=c["nass"],
        agronomy=c["agronomy"],
    )
