"""Bootstrap the catalog from packages/zariya_common/config/catalog_seed.json.

Idempotent: re-running updates existing rows (matched by code / alias) and never duplicates.
Usage:  uv run python backend/django_core/manage.py load_catalog_seed [--path FILE]
"""

import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.catalog.models import City, Commodity, CommodityAlias, Market, MarketAlias, Unit, UnitAlias
from apps.sources.models import DataSource

DEFAULT = Path(settings.REPO_ROOT) / "packages" / "zariya_common" / "config" / "catalog_seed.json"


class Command(BaseCommand):
    help = "Load/refresh catalog seed data (sources, units, commodities, cities, markets, aliases)."

    def add_arguments(self, parser):
        parser.add_argument("--path", type=Path, default=DEFAULT)

    @transaction.atomic
    def handle(self, *args, path: Path, **opts):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        counts: dict[str, list[int]] = {}

        def up(model, lookup, defaults, label):
            """Create, or update ONLY the fields that changed. Deliberately not update_or_create(): that takes
            SELECT ... FOR UPDATE on every row, which conflicts with the FK locks of a concurrently running ingestion
            job and deadlocked on 2026-12-02 (seed step of reprocess-amis vs the weather backfill). An unchanged row is
            now not touched at all; a changed row gets a plain UPDATE (FOR NO KEY UPDATE), which FK checks don't block."""
            obj = model.objects.filter(**lookup).first()
            c = counts.setdefault(label, [0, 0, 0])
            if obj is None:
                model.objects.create(**lookup, **defaults)
                c[0] += 1
                return
            changed = []
            for name, value in defaults.items():
                field = model._meta.get_field(name)
                if getattr(obj, field.attname if field.is_relation else name) != (
                        value.pk if field.is_relation and value is not None else field.to_python(value)):
                    setattr(obj, name, value)
                    changed.append(name)
            if changed:
                obj.save(update_fields=[*changed, *(["updated_at"] if hasattr(obj, "updated_at") else [])])
                c[1] += 1
            else:
                c[2] += 1

        for s in data["sources"]:
            up(DataSource, {"code": s["code"]}, {k: v for k, v in s.items() if k != "code"}, "sources")
        src = {s.code: s for s in DataSource.objects.all()}
        for u in data["units"]:
            up(Unit, {"code": u["code"]}, {k: v for k, v in u.items() if k != "code"}, "units")
        unit = {u.code: u for u in Unit.objects.all()}
        for a in data["unit_aliases"]:
            up(UnitAlias, {"source": src[a["source"]], "alias": a["alias"]}, {"unit": unit[a["unit"]]}, "unit_aliases")
        for c in data["commodities"]:
            d = {k: v for k, v in c.items() if k not in ("code", "default_unit")}
            up(Commodity, {"code": c["code"]}, {**d, "default_unit": unit[c["default_unit"]]}, "commodities")
        com = {c.code: c for c in Commodity.objects.all()}
        for a in data["commodity_aliases"]:
            up(CommodityAlias, {"source": src[a["source"]] if a["source"] else None, "alias": a["alias"]},
               {"commodity": com[a["commodity"]]}, "commodity_aliases")
        for c in data["cities"]:
            up(City, {"code": c["code"]}, {k: v for k, v in c.items() if k != "code"}, "cities")
        city = {c.code: c for c in City.objects.all()}
        for m in data["markets"]:
            d = {k: v for k, v in m.items() if k not in ("code", "city")}
            up(Market, {"code": m["code"]}, {**d, "city": city[m["city"]]}, "markets")
        mk = {m.code: m for m in Market.objects.all()}
        for a in data["market_aliases"]:
            up(MarketAlias, {"source": src[a["source"]], "alias": a["alias"]},
               {"market": mk[a["market"]], "external_id": a.get("external_id", "")}, "market_aliases")

        for label, (created, updated, unchanged) in counts.items():
            self.stdout.write(f"{label:18} created={created} updated={updated} unchanged={unchanged}")
