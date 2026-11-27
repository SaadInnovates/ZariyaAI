from datetime import date

import pytest
from django.core.management import call_command

from apps.catalog.models import Commodity, CommodityAlias, Market
from apps.sources.freshness import compute_freshness
from apps.sources.models import DataSource


@pytest.mark.django_db
def test_seed_is_idempotent():
    call_command("load_catalog_seed")
    counts = (Commodity.objects.count(), CommodityAlias.objects.count(), Market.objects.count(),
              DataSource.objects.count())
    call_command("load_catalog_seed")
    assert (Commodity.objects.count(), CommodityAlias.objects.count(), Market.objects.count(),
            DataSource.objects.count()) == counts
    assert Commodity.objects.get(code="potato").aliases.filter(source__code="amis", alias="Potato Fresh").exists()
    assert Market.objects.get(code="lahore_amis").city.code == "lahore"


@pytest.mark.parametrize("latest,failures,expected", [
    (date(2026, 11, 26), 0, "fresh"),      # 1 day old
    (date(2026, 11, 25), 0, "delayed"),    # 2 days
    (date(2026, 11, 24), 0, "delayed"),    # 3 days
    (date(2026, 11, 23), 0, "stale"),      # 4 days
    (None, 0, "no_data"),
    (date(2026, 11, 26), 3, "source_unavailable"),
])
def test_freshness_thresholds(latest, failures, expected):
    f = compute_freshness(latest_observation_date=latest, today=date(2026, 11, 27), delayed_after_days=2,
                          stale_after_days=4, consecutive_failures=failures, unavailable_after_failures=3)
    assert f.status == expected


def test_freshness_rejects_inconsistent_thresholds():
    with pytest.raises(ValueError):
        compute_freshness(latest_observation_date=None, today=date(2026, 11, 27), delayed_after_days=5,
                          stale_after_days=2)
