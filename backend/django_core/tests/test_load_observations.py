"""End-to-end load: real AMIS fixture -> pipelines (transform/standardize/validate/dedup) -> DB upsert."""

from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from django.core.management import call_command
from django.db import IntegrityError, transaction

from apps.prices.models import PriceObservation
from apps.prices.services import LoadError, upsert_observations
from apps.sources.services import register_raw_fetch
from pipelines.ingestion.raw_store import RawStore
from pipelines.ingestion.sources import amis
from pipelines.processing.catalog import Catalog
from pipelines.processing.dedup import deduplicate
from pipelines.processing.standardize import standardize
from pipelines.processing.transform import amis_city_view_to_interim
from pipelines.processing.validate import validate

FIX = Path(__file__).resolve().parents[3] / "pipelines" / "tests" / "fixtures" / "amis" / "synthetic_city_2026-11-26.html"
D = date(2026, 11, 26)


@pytest.fixture
def seeded(db):
    call_command("load_catalog_seed")


def process(html: str, store: RawStore, fetched_at: datetime):
    rec = store.save("amis", html.encode("utf-8"), extension="html", request={"url": amis.VIEW_URL},
                     fetched_at=fetched_at, publication_date=D)
    rf = register_raw_fetch(rec)
    _, grid = amis.parse_price_grid(html, expected_date=D)
    interim, _ = amis_city_view_to_interim(grid, price_date=D, market_raw="Lahore", raw_sha256=rec.sha256,
                                           fetched_at=fetched_at)
    std, _ = standardize(interim, Catalog.from_seed())
    checked = validate(std, today=date(2026, 11, 27))
    rows, _ = deduplicate(checked[checked.quality_status != "invalid"])
    return rows, {rec.sha256: rf}


def test_load_is_idempotent_and_keeps_provenance(seeded, tmp_path):
    store = RawStore(tmp_path)
    html = FIX.read_text(encoding="utf-8")
    t1 = datetime(2026, 11, 26, 10, tzinfo=timezone.utc)
    rows, rfs = process(html, store, t1)
    first = upsert_observations(rows, raw_fetches=rfs)
    assert first.inserted == len(rows) > 0
    again = upsert_observations(rows, raw_fetches=rfs)
    assert (again.inserted, again.updated, again.unchanged) == (0, 0, len(rows))
    obs = PriceObservation.objects.get(commodity__code="rice_basmati_super", market__code="lahore_amis")
    assert obs.price_type == "wholesale" and obs.unit_original == "Rs/100Kg" and obs.unit_std.code == "pkr_per_kg"
    assert obs.fqp_price == Decimal("27000.0000") and obs.fqp_price_std == Decimal("270.0000")
    assert obs.raw_fetch.sha256 in rfs and obs.raw_fetch.source.code == "amis"


def test_changed_value_creates_revision_and_older_fetch_is_ignored(seeded, tmp_path):
    store = RawStore(tmp_path)
    html = FIX.read_text(encoding="utf-8")
    rows, rfs = process(html, store, datetime(2026, 11, 26, 10, tzinfo=timezone.utc))
    upsert_observations(rows, raw_fetches=rfs)

    revised = html.replace("27000", "26000", 1)  # source lowers rice Min later that day (still <= Max)
    assert revised != html
    rows2, rfs2 = process(revised, store, datetime(2026, 11, 26, 18, tzinfo=timezone.utc))
    res = upsert_observations(rows2, raw_fetches=rfs2)
    assert res.updated == 1
    obs = PriceObservation.objects.get(commodity__code="rice_basmati_super", market__code="lahore_amis")
    assert obs.revision == 1 and obs.revisions.count() == 1
    assert obs.revisions.first().previous_values["min_price"] == "27000.0000"

    # replaying the OLD payload must not roll the value back
    res_old = upsert_observations(rows, raw_fetches=rfs)
    assert res_old.updated == 0
    obs.refresh_from_db()
    assert obs.min_price == Decimal("26000.0000")


def test_invalid_rows_are_refused(seeded, tmp_path):
    rows, rfs = process(FIX.read_text(encoding="utf-8"), RawStore(tmp_path), datetime(2026, 11, 26, tzinfo=timezone.utc))
    bad = rows.copy()
    bad.loc[0, "quality_status"] = "invalid"
    with pytest.raises(LoadError):
        upsert_observations(bad, raw_fetches=rfs)


def test_db_rejects_min_greater_than_max(seeded, tmp_path):
    rows, rfs = process(FIX.read_text(encoding="utf-8"), RawStore(tmp_path), datetime(2026, 11, 26, tzinfo=timezone.utc))
    upsert_observations(rows, raw_fetches=rfs)
    obs = PriceObservation.objects.first()
    obs.min_price, obs.max_price = Decimal("10"), Decimal("5")
    with pytest.raises(IntegrityError), transaction.atomic():
        obs.save()


@pytest.mark.django_db
def test_admin_pages_load(admin_client):
    call_command("load_catalog_seed")
    for url in ["/admin/", "/admin/catalog/commodity/", "/admin/catalog/market/", "/admin/sources/datasource/",
                "/admin/prices/priceobservation/", "/admin/ingestion/ingestionrun/"]:
        assert admin_client.get(url).status_code == 200, url
