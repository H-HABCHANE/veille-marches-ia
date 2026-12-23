from functools import lru_cache
from pathlib import Path

import yaml

RACINE = Path(__file__).resolve().parents[2]


@lru_cache
def charger() -> dict:
    return yaml.safe_load((RACINE / "config" / "profil.yaml").read_text(encoding="utf-8"))
