"""Load the demo seed fixtures from evals/seed/."""

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

SEED_DIR = Path(__file__).resolve().parents[3] / "evals" / "seed"


@lru_cache
def load(name: str) -> dict[str, Any]:
    with (SEED_DIR / f"{name}.yaml").open(encoding="utf-8") as f:
        data: dict[str, Any] = yaml.safe_load(f)
    return data


def kb_text(path: str) -> str:
    return (SEED_DIR / path).read_text(encoding="utf-8")
