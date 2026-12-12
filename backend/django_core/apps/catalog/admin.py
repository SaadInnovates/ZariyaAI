from django.contrib import admin

from apps.catalog.models import City, Commodity, CommodityAlias, Market, MarketAlias, Unit, UnitAlias


class CommodityAliasInline(admin.TabularInline):
    model = CommodityAlias
    extra = 1


class MarketAliasInline(admin.TabularInline):
    model = MarketAlias
    extra = 1


@admin.register(Commodity)
class CommodityAdmin(admin.ModelAdmin):
    list_display = ("code", "name_en", "name_ur", "category", "default_unit", "is_active", "forecast_enabled")
    list_editable = ("forecast_enabled",)
    list_filter = ("category", "is_active", "forecast_enabled")
    search_fields = ("code", "name_en", "name_ur", "aliases__alias")
    inlines = [CommodityAliasInline]


@admin.register(CommodityAlias)
class CommodityAliasAdmin(admin.ModelAdmin):
    list_display = ("alias", "source", "commodity")
    list_filter = ("source",)
    search_fields = ("alias", "commodity__name_en")


@admin.register(City)
class CityAdmin(admin.ModelAdmin):
    list_display = ("code", "name_en", "name_ur", "province", "latitude", "longitude")
    search_fields = ("code", "name_en")


@admin.register(Market)
class MarketAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "city", "market_type", "is_active")
    list_filter = ("market_type", "city", "is_active")
    search_fields = ("code", "name", "aliases__alias")
    inlines = [MarketAliasInline]


@admin.register(Unit)
class UnitAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "dimension", "kg_per_unit")


@admin.register(UnitAlias)
class UnitAliasAdmin(admin.ModelAdmin):
    list_display = ("alias", "source", "unit")
    list_filter = ("source",)
