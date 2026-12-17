"""Nodes `generate_answer`, `verify_numbers`, `template_answer`, `clarify`, `format_response`.

The model writes the answer from the tool results only; `verify_numbers` then checks that every number in it
appears in those results (CLAUDE.md rule 9). One rewrite is allowed; after that, or without a model, the answer is
built from deterministic templates, which pass the check by construction.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

from ai.prompts import ANSWER_SYSTEM, FORECAST_LABEL, LANGUAGE_RULE, PROMPT_VERSION, RETRY_NOTE
from ai.schemas import AnalystAnswer, AnalystState, Fact, ToolResult
from ai.tools.gateway import CatalogView

log = logging.getLogger(__name__)

MONTHS = {"en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
          "ur": ["جنوری", "فروری", "مارچ", "اپریل", "مئی", "جون", "جولائی", "اگست", "ستمبر", "اکتوبر", "نومبر", "دسمبر"]}
SOURCE_NAME = {"en": {"amis": "AMIS Punjab", "pbs": "PBS (SPI)", "open_meteo": "Open-Meteo (weather)"},
               "ur": {"amis": "AMIS پنجاب", "pbs": "PBS", "open_meteo": "Open-Meteo (موسم)"}}
STATUS = {"en": {"fresh": "fresh", "delayed": "delayed", "stale": "stale", "source_unavailable": "source unavailable",
                 "no_data": "no data"},
          "ur": {"fresh": "تازہ", "delayed": "تاخیر سے", "stale": "پرانا", "source_unavailable": "ذریعہ دستیاب نہیں",
                 "no_data": "ڈیٹا نہیں"}}
_URDU_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩٫٬", "01234567890123456789.,")


# ------------------------------------------------------------------ formatting helpers

def _d(v: Any) -> date | None:
    if isinstance(v, date):
        return v
    if isinstance(v, str) and len(v) >= 10:
        try:
            return date.fromisoformat(v[:10])
        except ValueError:
            return None
    return None


def fmt_date(v: Any, lang: str) -> str:
    d = _d(v)
    return f"{d.day} {MONTHS[lang][d.month - 1]} {d.year}" if d else "—"


def fmt_price(v: Any, lang: str) -> str:
    if v is None:
        return "—"
    return f"Rs {float(v):,.2f}" if lang == "en" else f"{float(v):,.2f} روپے"


UNIT_WORD = {"en": {}, "ur": {"kg": "کلو", "dozen": "درجن"}}


def per_unit(unit: Any, lang: str) -> str:
    """"per kg" / "per dozen" (Urdu "فی کلو" / "فی درجن") from a unit code such as pkr_per_dozen."""
    w = re.sub(r"^pkr[_ ]per[_ ]", "", str(unit or "pkr_per_kg"), flags=re.IGNORECASE).replace("_", " ")
    return f"فی {UNIT_WORD['ur'].get(w, w)}" if lang == "ur" else f"per {w}"


def fmt_pct(v: Any) -> str:
    return "—" if v is None else f"{float(v):+.1f}%"


# ------------------------------------------------------------------ number verification

_NUM = re.compile(r"\d(?:[\d,]*\d)?(?:\.\d+)?")     # no trailing comma: "16995," is "16995"


# models sometimes write narrow/no-break spaces and non-breaking hyphens ("2\u202fDec\u202f2026"): plain characters
# are easier to copy, search and read aloud by screen readers
_PLAIN = str.maketrans({"\u00a0": " ", "\u202f": " ", "\u2007": " ", "\u2009": " ", "\u2011": "-", "\u2010": "-"})


def plain_text(text: str) -> str:
    return text.translate(_PLAIN)


def numbers_in(text: str) -> list[str]:
    return [m.group(0) for m in _NUM.finditer(text.translate(_URDU_DIGITS))]


def _round(x: float, places: int) -> float:
    """Rounding as people do it (110.5 -> 111), not Python's banker's rounding."""
    return float(Decimal(repr(x)).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))


def _canon(x: float) -> str:
    return f"{_round(abs(x), 2):.2f}"


def allowed_numbers(state: AnalystState) -> set[str]:
    """Every number a correct answer may contain: values in the tool results (also rounded to 1 and 0 decimals),
    the parts of every date in them, tool arguments, and numbers the user wrote."""
    allowed: set[str] = set()

    def add(x: float) -> None:
        for v in (x, _round(x, 1), _round(x, 0)):
            allowed.add(_canon(v))

    def walk(o: Any) -> None:
        if isinstance(o, bool) or o is None:
            return
        if isinstance(o, (int, float)):
            add(float(o))
        elif isinstance(o, str):
            # digits inside names and labels from the data ("chronos3_small", version "2026-12-04_be016995")
            for n in numbers_in(o):
                try:
                    add(float(n.replace(",", "")))
                except ValueError:
                    pass
            d = _d(o)
            if d:
                for part in (d.day, d.month, d.year):
                    add(float(part))
            if isinstance(o, str) and len(o) >= 16 and o[10] == "T":     # ISO datetime -> hour/minute
                try:
                    t = datetime.fromisoformat(o)
                    add(float(t.hour)); add(float(t.minute))
                except ValueError:
                    pass
        elif isinstance(o, dict):
            for v in o.values():
                walk(v)
        elif isinstance(o, (list, tuple)):
            for v in o:
                walk(v)

    for r in state.get("tool_results", []):
        walk(r.data)
        walk(r.args)
    for n in numbers_in(state.get("query", "")):
        add(float(n.replace(",", "")))
    add(float(len(state.get("resolved").cities)) if state.get("resolved") else 0.0)
    return allowed


def unverified(text: str, allowed: set[str]) -> list[str]:
    bad = []
    for n in numbers_in(text):
        try:
            if _canon(float(n.replace(",", ""))) not in allowed:
                bad.append(n)
        except ValueError:
            bad.append(n)
    return bad


# ------------------------------------------------------------------ templates

def _names(state: AnalystState, cat: CatalogView, lang: str) -> tuple[str, dict[str, str]]:
    r = state.get("resolved")
    commodity = (r.commodity_name_ur if lang == "ur" and r and r.commodity_name_ur else r.commodity_name_en) if r else ""
    cities = {c.code: (c.name_ur if lang == "ur" and c.name_ur else c.name_en) for c in cat.cities}
    return commodity or "", cities


def _stale_note(f: dict, lang: str) -> str:
    if not f or f.get("status") == "fresh":
        return ""
    when, age = fmt_date(f.get("latest_observation_date"), lang), f.get("age_days")
    if lang == "ur":
        return f" یہ آج کی قیمت نہیں: یہ {when} کی آخری شائع شدہ قیمت ہے ({age} دن پرانی، {STATUS['ur'].get(f['status'], '')})."
    return f" This is not today's price: it is the latest published, from {when} ({age} days old, {STATUS['en'].get(f['status'], '')})."


def _template_one(res: ToolResult, commodity: str, cities: dict[str, str], lang: str) -> str:
    d, a = res.data or {}, res.args
    city = cities.get(a.get("city") or d.get("city") or "", a.get("city") or "")
    if not res.ok:
        if res.not_found and res.name == "get_forecast":
            if lang == "ur":
                return f"{city} میں {commodity} کی پیشگوئی دستیاب نہیں: یہ پیشگوئی کے دائرے میں شامل نہیں۔"
            return f"No forecast is available for {commodity} in {city}: Zariya does not forecast this series."
        if res.not_found:
            what = "forecast" if res.name == "get_forecast" else f"{a.get('price_type', 'wholesale')} price"
            if lang == "ur":
                return f"{city} میں {commodity} کا کوئی ڈیٹا موجود نہیں۔"
            return f"Zariya has no {what} data for {commodity} in {city}." if city else f"Zariya has no {what} data for {commodity}."
        return "یہ معلومات ابھی حاصل نہیں ہو سکیں۔" if lang == "ur" else f"This information could not be loaded right now ({res.error})."
    src = SOURCE_NAME[lang].get(d.get("source", ""), d.get("source", ""))
    if res.name == "get_latest_price":
        o = d["observation"]
        if lang == "ur":
            return (f"{city} میں {commodity} کی تازہ ترین قیمت {fmt_price(o['price'], lang)} {per_unit(d.get('unit'), lang)} ہے، "
                    f"{fmt_date(o['date'], lang)} کو {src} کے مطابق۔" + _stale_note(d.get("freshness"), lang))
        return (f"{commodity} in {city}: {fmt_price(o['price'], lang)} {per_unit(d.get('unit'), lang)} ({a.get('price_type', 'wholesale')}), "
                f"observed {fmt_date(o['date'], lang)} · {src}." + _stale_note(d.get("freshness"), lang))
    if res.name == "compare_markets":
        lines = []
        for m in d["markets"]:
            c = cities.get(m["city"], m["city"])
            if not m.get("ok"):
                lines.append(f"- {c}: " + ("ڈیٹا موجود نہیں" if lang == "ur" else "no data"))
                continue
            o = m["observation"]
            src_m = SOURCE_NAME[lang].get(m.get("source", ""), m.get("source", ""))
            stale = (" — " + STATUS[lang].get(m["freshness"]["status"], "")) if m.get("freshness", {}).get("status") != "fresh" else ""
            lines.append(f"- {c}: {fmt_price(o['price'], lang)} " + per_unit(m.get("unit"), lang) + ("، " if lang == "ur" else ", ")
                         + fmt_date(o["date"], lang) + f" · {src_m}{stale}")
        head = f"{commodity} کی تازہ ترین قیمتیں:" if lang == "ur" else f"Latest {d.get('price_type', 'wholesale')} prices of {commodity}:"
        return head + "\n" + "\n".join(lines)
    if res.name == "get_price_statistics":
        if lang == "ur":
            return (f"{city} میں {commodity}، {fmt_date(d['date_from'], lang)} سے {fmt_date(d['date_to'], lang)} تک "
                    f"({d['n_obs']} دن، {src}): اوسط {fmt_price(d['mean'], lang)}، کم سے کم {fmt_price(d['min'], lang)} "
                    f"({fmt_date(d['min_date'], lang)})، زیادہ سے زیادہ {fmt_price(d['max'], lang)} ({fmt_date(d['max_date'], lang)})، "
                    f"تبدیلی {fmt_pct(d.get('pct_change'))}۔")
        return (f"{commodity} in {city}, {fmt_date(d['date_from'], lang)} to {fmt_date(d['date_to'], lang)} "
                f"({d['n_obs']} days with a price, {src}): average {fmt_price(d['mean'], lang)} {per_unit(d.get('unit'), lang)}; lowest "
                f"{fmt_price(d['min'], lang)} on {fmt_date(d['min_date'], lang)}; highest {fmt_price(d['max'], lang)} on "
                f"{fmt_date(d['max_date'], lang)}; change over the period {fmt_pct(d.get('pct_change'))}.")
    if res.name == "get_price_history":
        pts = [p for p in d.get("points", []) if p.get("price") is not None]
        if not pts:
            return "اس مدت میں کوئی قیمت موجود نہیں۔" if lang == "ur" else f"No {commodity} prices in {city} in this period."
        key = next(k for k in ("date", "period_end", "period_start") if k in pts[0])
        first, last = pts[0], pts[-1]
        lo, hi = min(pts, key=lambda p: p["price"]), max(pts, key=lambda p: p["price"])
        if lang == "ur":
            return (f"{city} میں {commodity} ({src}): {fmt_date(first[key], lang)} کو {fmt_price(first['price'], lang)} سے "
                    f"{fmt_date(last[key], lang)} کو {fmt_price(last['price'], lang)}؛ کم سے کم {fmt_price(lo['price'], lang)}، "
                    f"زیادہ سے زیادہ {fmt_price(hi['price'], lang)}۔")
        return (f"{commodity} in {city} ({src}, {len(pts)} {'days' if key == 'date' else 'periods'} with a price): "
                f"{fmt_price(first['price'], lang)} on {fmt_date(first[key], lang)} and {fmt_price(last['price'], lang)} on "
                f"{fmt_date(last[key], lang)}; lowest {fmt_price(lo['price'], lang)} ({fmt_date(lo[key], lang)}), highest "
                f"{fmt_price(hi['price'], lang)} ({fmt_date(hi[key], lang)}). These are observed prices; they do not show why prices moved.")
    if res.name == "get_forecast":
        f = d.get("forecast")
        if not f:
            reason = d.get("reason") or ""
            return (f"{city} میں {commodity} کی پیشگوئی دستیاب نہیں ({reason})۔" if lang == "ur"
                    else f"No forecast is available for {commodity} in {city}: {reason}.")
        label = FORECAST_LABEL[lang]
        model = f.get("model") or {}
        pts = "; ".join(
            (f"{p['horizon']} ہفتے بعد ({fmt_date(p['target_week'], lang)} تک کا ہفتہ): {fmt_price(p['yhat'], lang)}" if lang == "ur"
             else f"{p['horizon']} week{'s' if p['horizon'] > 1 else ''} ahead (week to {fmt_date(p['target_week'], lang)}): {fmt_price(p['yhat'], lang)}")
            for p in f["points"])
        warn = ""
        if "stale_forecast" in (f.get("warnings") or []):
            warn = (" یہ پیشگوئی نئی قیمتوں سے پہلے بنی تھی۔" if lang == "ur"
                    else " Newer prices exist than this forecast was made from.")
        if "last_run_failed" in (f.get("warnings") or []):
            warn += (" آخری پیشگوئی رن ناکام رہا؛ یہ پچھلی کامیاب پیشگوئی ہے۔" if lang == "ur"
                     else " The last forecast run failed; this is the previous successful forecast.")
        if lang == "ur":
            return (f"{label} {city} میں {commodity} کی ہفتہ وار اوسط قیمت کا اندازہ — {pts}۔ یہ اندازہ ہے، اصل قیمت نہیں "
                    f"(ماڈل ورژن {model.get('version', '')}، {fmt_date(f['based_on_last_observation_date'], lang)} تک کی قیمتوں سے)۔" + warn)
        return (f"{label} expected weekly average wholesale price of {commodity} in {city} — {pts} {per_unit(d.get('unit'), lang)}. This is an "
                f"estimate, not an observed price (Zariya forecast model version {model.get('version', '')}, from prices up to "
                f"{fmt_date(f['based_on_last_observation_date'], lang)})." + warn)
    if res.name == "get_market_overview":
        return _overview_text(d, cities, lang)
    if res.name == "get_data_freshness":
        lines = []
        for s in d.get("sources", []):
            name = SOURCE_NAME[lang].get(s["source"], s["source"])
            lines.append(f"- {name}: {STATUS[lang].get(s['status'], s['status'])}, "
                         + (f"آخری ڈیٹا {fmt_date(s['latest_observation_date'], lang)}" if lang == "ur"
                            else f"latest data {fmt_date(s['latest_observation_date'], lang)}"))
        behind = [x for x in d.get("series", []) if x.get("status") != "fresh"]
        if behind:
            lines.append(("پیچھے رہ جانے والی سیریز: " if lang == "ur" else "Series behind: ") + ", ".join(
                f"{x['commodity']} @ {x['market']} ({fmt_date(x['latest_observation_date'], lang)})" for x in behind[:5]))
        return ("ڈیٹا کتنا تازہ ہے:" if lang == "ur" else "How current the data is:") + "\n" + "\n".join(lines)
    return ""


_FULL_MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
                "november", "december"]


def _month(m: Any, lang: str) -> str:
    """Short month name in the answer's language, from a month number or an English month name."""
    if not m:
        return "—"
    i = int(m) - 1 if str(m).isdigit() else _FULL_MONTHS.index(str(m).lower())
    return MONTHS[lang][i]


def _ov_name(r: dict, lang: str) -> str:
    return (r.get("name_ur") if lang == "ur" else None) or r.get("name_en") or r["commodity"]


def _overview_text(d: dict, cities: dict[str, str], lang: str) -> str:
    """A market overview in words: only the tool's numbers, ordered as the tool ranked them, and its disclaimer."""
    city = cities.get(d.get("city", ""), d.get("city", ""))
    rows = {r["commodity"]: r for r in d.get("commodities", [])}
    asof = fmt_date(d.get("latest_observation_date"), lang)
    gy, ry = d.get("growth_years", 5), d.get("risk_years", 3)
    disclaimer = (d.get("disclaimer") or {}).get(lang, "")
    if d.get("commodity"):
        r = rows[d["commodity"]]
        name, unit = _ov_name(r, lang), per_unit(r.get("unit"), lang)
        lat = r.get("latest") or {}
        st = d.get("storage_best")
        if lang == "ur":
            parts = [f"{city} منڈی میں {name} (AMIS، {asof} تک کی قیمتیں): آخری قیمت {fmt_price(lat.get('price'), lang)} {unit} "
                     f"({fmt_date(lat.get('date'), lang)})۔"]
            if r.get("growth_pct_per_year_over_last_5_years") is not None:
                parts.append(f"پچھلے {gy} سال میں قیمت اوسطاً {fmt_pct(r['growth_pct_per_year_over_last_5_years'])} سالانہ بدلی (مہنگائی سے پہلے)۔")
            if r.get("typical_weekly_move_pct_over_last_3_years") is not None:
                parts.append(f"پچھلے {ry} سال میں عام ہفتہ وار اتار چڑھاؤ {r['typical_weekly_move_pct_over_last_3_years']:.1f}% رہا (زیادہ = زیادہ خطرہ)۔")
            if r.get("cheapest_month"):
                parts.append(f"عام طور پر سب سے سستا {_month(r['cheapest_month'], lang)} اور سب سے مہنگا {_month(r['dearest_month'], lang)} "
                             f"میں ({r.get('seasonal_swing_index_points')} پوائنٹس کا فرق، {r.get('years_of_seasonal_data')} سال کا ڈیٹا)۔")
            if st:
                parts.append(f"ذخیرہ: {_month(st['buy_in_month'], lang)} میں خرید کر {st['hold_months']} مہینے رکھنے پر قیمت {st['years_observed']} میں سے "
                             f"{st['share_of_years_price_rose_pct']:.0f}% سالوں میں بڑھی، درمیانی تبدیلی {fmt_pct(st['median_price_change_pct'])}۔")
            return " ".join(parts) + "\n\n" + disclaimer
        parts = [f"{name} in the {city} mandi (AMIS, prices up to {asof}): latest {fmt_price(lat.get('price'), lang)} {unit} "
                 f"on {fmt_date(lat.get('date'), lang)}."]
        if r.get("growth_pct_per_year_over_last_5_years") is not None:
            parts.append(f"Over the last {gy} years the price changed {fmt_pct(r['growth_pct_per_year_over_last_5_years'])} a year on average (before inflation).")
        if r.get("typical_weekly_move_pct_over_last_3_years") is not None:
            parts.append(f"A typical week-to-week move over the last {ry} years was {r['typical_weekly_move_pct_over_last_3_years']:.1f}% (higher = riskier).")
        if r.get("cheapest_month"):
            parts.append(f"It is usually cheapest in {_month(r['cheapest_month'], lang)} and dearest in {_month(r['dearest_month'], lang)}, "
                         f"{r.get('seasonal_swing_index_points')} points apart ({r.get('years_of_seasonal_data')} years of data).")
        if st:
            parts.append(f"Storage record: bought in {_month(st['buy_in_month'], lang)} and held {st['hold_months']} months, the price rose in "
                         f"{st['share_of_years_price_rose_pct']:.0f}% of {st['years_observed']} years, with a median change of {fmt_pct(st['median_price_change_pct'])}.")
        return " ".join(parts) + "\n\n" + disclaimer

    def line(codes: list[str], fn) -> str:
        return ", ".join(fn(rows[c]) for c in codes if c in rows)
    g = line(d.get("fastest_growth", []), lambda r: f"{_ov_name(r, lang)} {fmt_pct(r['growth_pct_per_year_over_last_5_years'])}")
    s = line(d.get("steadiest", []), lambda r: f"{_ov_name(r, lang)} {r['typical_weekly_move_pct_over_last_3_years']:.1f}%")
    w = line(d.get("largest_seasonal_swing", []), lambda r: (
        f"{_ov_name(r, lang)} ({_month(r['cheapest_month'], lang)} → {_month(r['dearest_month'], lang)}, {r['seasonal_swing_index_points']})"))
    n = d.get("n_commodities")
    if lang == "ur":
        out = [f"{city} منڈی میں AMIS کی پچھلی قیمتوں کے مطابق ({asof} تک، {n} اشیاء جن کی قیمتیں تازہ ہیں):"]
        if g:
            out.append(f"- پچھلے {gy} سال میں سب سے زیادہ سالانہ اضافہ (مہنگائی سے پہلے): {g}")
        if s:
            out.append(f"- سب سے مستحکم قیمتیں (پچھلے {ry} سال کا عام ہفتہ وار اتار چڑھاؤ): {s}")
        if w:
            out.append(f"- سب سے بڑا موسمی فرق (سستا مہینہ → مہنگا مہینہ، پوائنٹس): {w}")
        out.append("کسی ایک چیز کی تفصیل یا اگلے ہفتوں کی پیشگوئی کے لیے اس کا نام لے کر پوچھیں۔")
        return "\n".join(out) + "\n\n" + disclaimer
    out = [f"From past AMIS prices in the {city} mandi (up to {asof}; {n} commodities with current prices):"]
    if g:
        out.append(f"- Grew fastest over the last {gy} years (per year, before inflation): {g}")
    if s:
        out.append(f"- Steadiest prices (typical week-to-week move over the last {ry} years): {s}")
    if w:
        out.append(f"- Largest seasonal swings (cheapest → dearest month, index points): {w}")
    out.append("Ask about one commodity by name for its details, or for its forecast for the next weeks.")
    return "\n".join(out) + "\n\n" + disclaimer


def template_text(state: AnalystState, cat: CatalogView) -> str:
    lang = state["language"]
    commodity, cities = _names(state, cat, lang)
    results = state.get("tool_results", [])
    actual = [r for r in results if r.name != "get_forecast"]
    forecast = [r for r in results if r.name == "get_forecast"]
    parts = [_template_one(r, commodity, cities, lang) for r in actual + forecast]
    return "\n\n".join(p for p in parts if p)


# ------------------------------------------------------------------ facts (cards in the UI)

def build_facts(state: AnalystState, cat: CatalogView) -> list[Fact]:
    # The cards around these labels are English UI ("Observed prices", "per kg"), so the labels are English too,
    # whatever the answer's language: mixing scripts in one line reads badly in both directions.
    commodity, cities = _names(state, cat, "en")
    facts: list[Fact] = []
    for res in state.get("tool_results", []):
        if not res.ok:
            continue
        d = res.data or {}
        if res.name in ("get_latest_price", "compare_markets"):
            rows = d["markets"] if res.name == "compare_markets" else [d]
            for m in rows:
                if not m.get("ok", True):
                    continue
                f = m.get("freshness") or {}
                facts.append(Fact(kind="actual", label=f"{commodity} · {cities.get(m.get('city'), m.get('city'))}",
                                  value=m["observation"]["price"], date=_d(m["observation"]["date"]),
                                  unit=m.get("unit") or "pkr_per_kg",
                                  source=SOURCE_NAME["en"].get(m.get("source"), m.get("source")),
                                  freshness=f.get("status"), age_days=f.get("age_days"),
                                  note=f"{m.get('price_type', 'wholesale')}"))
        elif res.name == "get_price_statistics":
            facts.append(Fact(kind="statistic", label=f"{commodity} · {cities.get(d.get('city'), d.get('city'))} · average",
                              value=d["mean"], date=_d(d["date_to"]), unit=d.get("unit") or "pkr_per_kg",
                              source=SOURCE_NAME["en"].get(d.get("source"), d.get("source")),
                              note=f"{fmt_date(d['date_from'], 'en')} – {fmt_date(d['date_to'], 'en')}, {d['n_obs']} days"))
        elif res.name == "get_forecast" and d.get("forecast"):
            fc = d["forecast"]
            model = fc.get("model") or {}
            for p in fc["points"]:
                h = p["horizon"]
                facts.append(Fact(kind="forecast", label=f"{commodity} · {cities.get(d.get('city'), d.get('city'))} · "
                                                         f"in {h} week{'s' if h > 1 else ''}",
                                  value=p["yhat"], date=_d(p["target_week"]), source="Zariya forecast",
                                  unit=d.get("unit") or "pkr_per_kg",
                                  note=f"model version {model.get('version', '')}; from prices up to "
                                       f"{fmt_date(fc['based_on_last_observation_date'], 'en')}"))
    return facts


# ------------------------------------------------------------------ nodes

def _evidence_notes(state: AnalystState) -> dict:
    ev = state["evidence"]
    return {"stale_or_delayed": ev.stale, "no_data": ev.missing, "forecast_unavailable": ev.forecast_unavailable,
            "tool_errors": ev.tool_errors}


def generate_answer(state: AnalystState, llm: BaseChatModel | None, cat: CatalogView) -> dict:
    attempts = state.get("attempts", 0) + 1
    if llm is None:
        return {"draft_answer": None, "attempts": attempts}
    lang = state["language"]
    commodity, cities = _names(state, cat, lang)
    context = {
        "question": state["query"], "today": state["today"].isoformat(), "commodity": commodity,
        "cities": [cities.get(c, c) for c in state["resolved"].cities],
        "tool_results": [{"tool": r.name, "ok": r.ok, "data": r.data, "error": r.error} for r in state["tool_results"]],
        "notes": _evidence_notes(state),
    }
    msgs = [SystemMessage(ANSWER_SYSTEM.format(forecast_label=FORECAST_LABEL[lang], language_rule=LANGUAGE_RULE[lang])),
            HumanMessage(json.dumps(context, ensure_ascii=False, default=str))]
    if state.get("unverified_numbers"):
        msgs.append(HumanMessage(RETRY_NOTE.format(numbers=", ".join(state["unverified_numbers"]))))
    try:
        text = llm.invoke(msgs).content
        text = text if isinstance(text, str) else " ".join(str(t.get("text", "")) for t in text if isinstance(t, dict))
    except Exception as e:  # noqa: BLE001
        log.warning("generate_answer: LLM failed (%s)", type(e).__name__)
        return {"draft_answer": None, "attempts": attempts, "errors": [*state.get("errors", []), f"answer: {type(e).__name__}"]}
    draft = plain_text(text).strip() or None
    return {"draft_answer": add_missing_season(draft, state, commodity, lang) if draft else None, "attempts": attempts}


SEASON_RE = re.compile(r"usually publishes it (.+?)\s*$")


def add_missing_season(text: str, state: AnalystState, commodity: str, lang: str) -> str:
    """An out-of-season forecast answer must name the months AMIS usually publishes the commodity. The LLM sometimes
    drops them (evaluation E18, 2026-12-13); they come from the tool result, so adding them is never an invention."""
    for r in state.get("tool_results", []):
        d = r.data or {}
        if r.name != "get_forecast" or d.get("forecast"):
            continue
        m = SEASON_RE.search(str(d.get("reason") or ""))
        if m and m.group(1) not in text:
            months = m.group(1)
            text += (f" AMIS عام طور پر {commodity} کی قیمتیں {months} میں شائع کرتا ہے۔" if lang == "ur"
                     else f" AMIS usually publishes {commodity} prices {months}.")
    return text


def forecast_values(state: AnalystState) -> set[str]:
    """Forecast numbers in the tool results (2 and 1 decimals, canonical form)."""
    out: set[str] = set()
    for r in state.get("tool_results", []):
        if r.name == "get_forecast" and r.ok:
            for p in ((r.data or {}).get("forecast") or {}).get("points", []):
                if p.get("yhat") is not None:
                    out |= {_canon(float(p["yhat"])), _canon(_round(float(p["yhat"]), 1))}
    return out


def mixed_forecasts(text: str, state: AnalystState) -> list[str]:
    """Forecast numbers written outside a paragraph that starts with the forecast label (CLAUDE.md rule 9)."""
    fc = forecast_values(state)
    if not fc:
        return []
    label = FORECAST_LABEL[state.get("language", "en")]
    bad = []
    for para in text.split("\n\n"):
        if label in para:
            continue
        for n in numbers_in(para):
            try:
                if _canon(float(n.replace(",", ""))) in fc:
                    bad.append(f"{n} (a forecast, written outside the '{label}' paragraph)")
            except ValueError:
                pass
    return bad


def verify_numbers(state: AnalystState) -> dict:
    draft = state.get("draft_answer")
    if not draft:
        return {"unverified_numbers": []}
    return {"unverified_numbers": unverified(draft, allowed_numbers(state)) + mixed_forecasts(draft, state)}


def _flags(state: AnalystState) -> dict[str, bool]:
    ev = state.get("evidence")
    if not ev:
        return {}
    return {"stale": bool(ev.stale), "missing": bool(ev.missing), "forecast_unavailable": bool(ev.forecast_unavailable),
            "tool_error": bool(ev.tool_errors), "has_forecast": ev.has_forecast, "has_actuals": ev.has_actuals}


_DISCLAIMER_WORD = re.compile(r"disclaimer|ڈس\s?کلیمر|دستبرداری", re.IGNORECASE)
_SENTENCE = re.compile(r"[^.۔!?؟]*[.۔!?؟]?")


def drop_stray_disclaimer(text: str, state: AnalystState) -> str:
    """Only get_market_overview returns a disclaimer. Live answers to price questions sometimes ended with
    "Disclaimer:" and nothing after it, or "disclaimer not available" (2026-12-17); such a sentence says nothing
    and is removed. Overview answers keep theirs, which the prompt requires word for word."""
    if any(r.ok and r.name == "get_market_overview" for r in state.get("tool_results", [])):
        return text
    if not _DISCLAIMER_WORD.search(text):
        return text
    kept = [m.group(0) for m in _SENTENCE.finditer(text) if m.group(0).strip() and not _DISCLAIMER_WORD.search(m.group(0))]
    out = "".join(kept).strip()
    out = _DISCLAIMER_WORD.split(out)[0].rstrip(" :،,")  # "... AMIS. Disclaimer:" with no full stop after it
    return out or text


def format_response(state: AnalystState, cat: CatalogView, model_label: str | None) -> dict:
    lang = state.get("language", "en")
    common = {"language": lang, "model": model_label, "prompt_version": PROMPT_VERSION}
    clar = state.get("clarification")
    if clar:
        text = clarify_text(clar, lang)
        return {"answer": AnalystAnswer(text=text, mode="clarify", numbers_verified=not numbers_in(text), **common)}
    draft, bad = state.get("draft_answer"), state.get("unverified_numbers") or []
    if draft and not bad:
        text, mode = drop_stray_disclaimer(draft, state), "llm"
    else:
        text, mode = template_text(state, cat), "template"
        if draft and bad:
            log.warning("verify_numbers: model answer rejected, numbers not in tool results: %s", bad)
    if not text:
        text = "I could not find data to answer this." if lang == "en" else "اس سوال کا جواب دینے کے لیے ڈیٹا نہیں ملا۔"
    return {"answer": AnalystAnswer(text=text, mode=mode, facts=build_facts(state, cat), tools_used=state.get("tool_calls", []),
                                    flags=_flags(state), numbers_verified=not unverified(text, allowed_numbers(state)),
                                    **common)}


def clarify_text(c, lang: str) -> str:
    opts = ", ".join(c.options)
    if lang == "ur":
        return {
            "unknown_commodity": f"Zariya میں '{c.asked}' شامل نہیں۔ دستیاب اشیاء: {opts}۔",
            "ambiguous_commodity": f"'{c.asked}' سے کون سی چیز مراد ہے؟ {opts}۔",
            "unknown_city": f"Zariya '{c.asked}' کا ڈیٹا نہیں رکھتا۔ دستیاب شہر: {opts}۔",
            "missing_commodity": f"کس چیز کی قیمت چاہیے؟ مثلاً: {opts}۔",
            "out_of_scope": f"میں منڈی کی قیمتوں، رجحانات، پیشگوئیوں اور پچھلی قیمتوں کے لحاظ سے کون سی چیز بہتر رہی، اس کے بارے میں بتا سکتا ہوں۔ مثلاً: {opts}۔",
        }[c.reason]
    return {
        "unknown_commodity": f"Zariya does not cover '{c.asked}'. Covered commodities include: {opts}.",
        "ambiguous_commodity": f"Which one do you mean by '{c.asked}'? {opts}.",
        "unknown_city": f"Zariya has no data for '{c.asked}'. Covered cities: {opts}.",
        "missing_commodity": f"Which commodity do you mean? For example: {opts}.",
        "out_of_scope": f"I can answer questions about mandi prices, trends, forecasts, data freshness and which commodities did well in past prices (growth, risk, best months), for example for: {opts}.",
    }[c.reason]
