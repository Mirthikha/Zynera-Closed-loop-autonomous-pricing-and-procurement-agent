from pathlib import Path
from typing import TypeVar

import yaml
from pydantic import BaseModel

from zynera.settings import get_settings

T = TypeVar("T", bound=BaseModel)


def load_config(filename: str, model: type[T], config_dir: Path | None = None) -> T:
    """Load a YAML file and validate it against a Pydantic model."""
    base = config_dir if config_dir is not None else get_settings().config_dir
    path = base / filename
    if not path.is_file():
        raise FileNotFoundError(f"Config file not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        raw = yaml.safe_load(handle) or {}
    return model.model_validate(raw)