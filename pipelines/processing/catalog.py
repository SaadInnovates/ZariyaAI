"""Catalog lookups used by the processing pipeline.

In production the catalog comes from the database (Django models, built with
`Catalog.from_records`); notebooks and tests can build it from the seed file.
Lookups are exact on a normalised alias (case/whitespace-insensitive); a source-specific
alias wins over a generic one. Unknown names return None - never a guess.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from zariya_common.config.settings import REPO_ROOT

SEED_PATH = REPO_ROOT / "packages" / "zariya_common" / "config" / "catalog_seed.json"


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", str(text)).strip().casefold()


@dataclass(frozen=True)
class UnitInfo:
    code: str
    dimension: str
    kg_per_unit: float | None


class Catalog:
    def __init__(self, *, units: list[dict], unit_aliases: list[dict], commodities: list[dict],
                 commodity_aliases: list[dict], markets: list[dict], market_aliases: list[dict]) -> None:
        self.units = {u["code"]: UnitInfo(u["code"], u["dimension"], u.get("kg_per_unit")) for u in units}
        self.commodities = {c["code"]: c for c in commodities}
        self.markets = {m["code"]: m for m in markets}
        self._unit_alias = {(a.get("source"), norm(a["alias"])): a["unit"] for a in unit_aliases}
        self._commodity_alias = {(a.get("source"), norm(a["alias"])): a["commodity"] for a in commodity_aliases}
        self._market_alias = {(a.get("source"), norm(a["alias"])): a["market"] for a in market_aliases}

    @classmethod
    def from_seed(cls, path: Path = SEED_PATH) -> "Catalog":
        data: dict[str, Any] = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(**{k: data[k] for k in ("units", "unit_aliases", "commodities", "commodity_aliases",
                                           "markets", "market_aliases")})

    @staticmethod
    def _lookup(table: dict, source: str | None, name: str) -> str | None:
        key = norm(name)
        return table.get((source, key)) or table.get((None, key))

    def commodity_code(self, source: str, name: str) -> str | None:
        return self._lookup(self._commodity_alias, source, name)

    def market_code(self, source: str, name: str) -> str | None:
        return self._lookup(self._market_alias, source, name)

    def city_code(self, market_code: str | None) -> str | None:
        return self.markets.get(market_code, {}).get("city") if market_code else None

    def unit_code(self, source: str, unit_raw: str) -> str | None:
        return self._lookup(self._unit_alias, source, unit_raw)

    def to_per_kg_factor(self, unit_code: str | None) -> float | None:
        """Multiply a price in `unit_code` by this factor to get PKR/kg; None if not a mass unit."""
        info = self.units.get(unit_code) if unit_code else None
        if info is None or info.dimension != "mass" or not info.kg_per_unit:
            return None
        return 1.0 / float(info.kg_per_unit)
