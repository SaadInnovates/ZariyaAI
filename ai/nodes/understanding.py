"""Nodes `intake`, `understand`, `resolve_entities` (docs/LANGGRAPH_DESIGN.md §2).

`understand` asks the LLM for a structured `Understanding`; when there is no LLM, or it fails, a deterministic
keyword parser does the same job. Either way `resolve_entities` maps the names to catalog codes with the catalog's
own names, Urdu names and aliases (no hardcoded commodity or city lists, CLAUDE.md rule 6).
"""

from __future__ import annotations

import difflib
import logging
import re
import unicodedata

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

from ai.prompts import UNDERSTAND_SYSTEM
from ai.schemas import AnalystState, Clarification, Resolved, Understanding
from ai.tools.gateway import CatalogView

log = logging.getLogger(__name__)

_ARABIC = re.compile(r"[؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿]")
_LATIN = re.compile(r"[A-Za-z]")
# Urdu letters that have look-alike Arabic code points in typed text
_UR_NORMALISE = str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک", "ه": "ہ", "ۀ": "ہ", "ة": "ہ"})


def detect_language(text: str) -> str:
    """'ur' when the question is mostly in Arabic script (Urdu), else 'en' (English or Roman Urdu)."""
    ar, la = len(_ARABIC.findall(text)), len(_LATIN.findall(text))
    return "ur" if ar > la else "en"


def norm(s: str) -> str:
    s = unicodedata.normalize("NFC", s).translate(_UR_NORMALISE).lower()
    s = re.sub(r"[ً-ٰٟ]", "", s)            # Arabic diacritics
    s = re.sub(r"[^\w\s]", " ", s.replace("_", " "))
    return re.sub(r"\s+", " ", s).strip()


def _plural_stems(word: str) -> list[str]:
    out = [word]
    if word.endswith("oes"):
        out.append(word[:-2])
    if word.endswith("es"):
        out.append(word[:-2])
    if word.endswith("s"):
        out.append(word[:-1])
    return out


# ------------------------------------------------------------------ catalog term index

def commodity_terms(cat: CatalogView, *, short_names: bool = True) -> dict[str, set[str]]:
    """normalised term -> commodity codes: code, English name, Urdu name and aliases; with `short_names` also the
    English name without its bracket part ("Wheat (grain)" -> "wheat")."""
    idx: dict[str, set[str]] = {}
    for c in cat.commodities:
        names = {c.code, c.name_en, c.name_ur, *c.aliases}
        if short_names:
            names.add(re.sub(r"\(.*?\)", "", c.name_en))
        for n in names:
            if n and norm(n):
                idx.setdefault(norm(n), set()).add(c.code)
    return idx


def city_terms(cat: CatalogView) -> dict[str, str]:
    idx: dict[str, str] = {}
    for c in cat.cities:
        for n in (c.code, c.name_en, c.name_ur):
            if n and norm(n):
                idx[norm(n)] = c.code
    return idx


def match_commodity(name: str, cat: CatalogView) -> list[str]:
    """Catalog codes a written commodity name can mean: exact term first, then plural forms, then first words of
    English names ("rice" -> every rice). Empty list = unknown."""
    n = norm(name)
    # full names first: "potato" is the exact name of `potato`, and only a short name of "Potato (store)"
    for idx in (commodity_terms(cat, short_names=False), commodity_terms(cat)):
        for cand in [n, *_plural_stems(n)]:
            if cand in idx:
                return sorted(idx[cand])
    words = set(n.split())
    hits = [c.code for c in cat.commodities if words and words <= set(norm(c.name_en).split())]
    return hits


def _find_terms(text: str, terms: dict) -> list[str]:
    """Catalog terms present in `text` as whole words, longest first, without overlaps."""
    t = f" {norm(text)} "
    found, taken = [], []
    for term in sorted(terms, key=len, reverse=True):
        for m in re.finditer(rf"(?<=\s){re.escape(term)}(?=\s)", t):
            if not any(m.start() < e and s < m.end() for s, e in taken):
                taken.append((m.start(), m.end()))
                found.append(term)
    # also plural English forms ("tomatoes")
    for word in t.split():
        for stem in _plural_stems(word)[1:]:
            if stem in terms and stem not in found:
                found.append(stem)
    return found


# ------------------------------------------------------------------ rule-based understanding

_KW = {
    "forecast": ["forecast", "predict", "prediction", "next week", "next month", "will be", "will the", "expected",
                 "future", "coming week", "going to", "agle hafte", "aglay haftay", "aindah", "پیشگوئی", "اگلے", "آئندہ",
                 "ہوگا", "ہو گا", "ہوگی", "ہو گی"],
    "compare_markets": ["compare", "comparison", " vs ", "versus", "across", "all three", "between", "muqabla",
                        "مقابلہ", "موازنہ"],
    "statistics": ["average", "mean", "highest", "lowest", "maximum", "minimum", "how much did", "change in",
                   "ausat", "اوسط", "سب سے زیادہ", "سب سے کم"],
    "history": ["history", "last month", "past", "trend", "previous", "since", "why did", "rise",
                "fall", "went up", "went down", "pichle", "پچھلے", "گزشتہ", "رجحان"],
    "freshness": ["how fresh", "how old", "up to date", "updated", "last update", "how recent", "freshness",
                  "اپ ڈیٹ", "کتنا پرانا", "کتنی پرانی"],
    # which commodity did well / what to buy, store or invest in (answered from past growth, risk and seasons)
    "market_overview": ["invest", "investment", "profit", "profitable", "return", "returns", "worth buying",
                        "best commodity", "which commodity", "which commodities", "what should i buy",
                        "should i buy", "should i store", "storage", "storing", "worth", "best time to buy",
                        "best time to sell", "cheapest month", "when to buy", "when to sell", "risky", "risk",
                        "grew", "growth", "growing", "safest", "stable",
                        "paisa lagaun", "paisa lagana", "paise lagaun", "sarmaya", "munafa", "nafa", "faida",
                        "kis mein", "kis me ", "kis cheez", "kya khareedun", "kya khareedu", "kab khareed", "kab bech",
                        "zakheera", "store karun", "store karu",
                        "سرمایہ", "منافع", "فائدہ", "ذخیرہ", "کس میں", "کب خرید", "کب بیچ", "کیا خریدوں"],
}
_PRICE_WORDS = ["price", "rate", "cost", "qeemat", "keemat", "bhao", "قیمت", "ریٹ", "بھاؤ", "نرخ"]
_RETAIL = ["retail", "shop", "consumer", "dukan", "دکان", "پرچون", "ریٹیل"]
_PERIODS = [("last_month", ["last month", "previous month", "pichle mahine", "پچھلے مہینے", "گزشتہ مہینے"]),
            ("last_3_months", ["3 months", "three months", "تین مہینے"]),
            ("last_year", ["last year", "past year", "12 months", "پچھلے سال", "گزشتہ سال"]),
            ("last_7_days", ["last week", "7 days", "seven days", "پچھلے ہفتے"]),
            ("last_4_weeks", ["4 weeks", "four weeks", "30 days", "چار ہفتے"])]


def _has(text: str, words: list[str]) -> bool:
    t = f" {text.lower()} "
    return any(w.lower() in t for w in words)


def rules_understand(query: str, cat: CatalogView) -> Understanding:
    c_terms, city_idx = commodity_terms(cat), city_terms(cat)
    commodities = _find_terms(query, c_terms)
    if not commodities:
        # one word of a catalog name alone ("rice", "basmati") -> resolve_entities asks which one is meant;
        # first words of names first, then other words of 4+ letters (not "new"/"old"-style qualifiers)
        heads = {norm(c.name_en).split()[0] for c in cat.commodities if norm(c.name_en)}
        words = {w for c in cat.commodities for w in norm(re.sub(r"\(.*?\)", "", c.name_en)).split() if len(w) >= 4}
        q_words = norm(query).split()
        commodities = ([w for w in q_words if w in heads] or [w for w in q_words if w in words])[:1]
    cities = _find_terms(query, city_idx)
    intents = [i for i in ("forecast", "compare_markets", "statistics", "history", "freshness") if _has(query, _KW[i])]
    if _has(query, _KW["market_overview"]):
        # "which grew fastest" / "should I invest in tomato": the overview answers it; a plain history/statistics
        # keyword in the same question ("growth since ...") is covered by the overview's numbers
        intents = ["market_overview", *[i for i in intents if i in ("forecast",)]]
    period = next((p for p, words in _PERIODS if _has(query, words)), None)
    if not commodities and "freshness" not in intents:
        if _has(query, ["data", "ڈیٹا", "amis", "pbs"]) and _has(query, ["fresh", "latest", "تازہ"]):
            intents = ["freshness"]
        elif not intents:
            # a price question about something we cannot name -> ask which commodity (not "off-topic")
            intents = ["latest_price"] if _has(query, _PRICE_WORDS) else ["out_of_scope"]
    if commodities and not (set(intents) - {"freshness"}):
        intents = ["latest_price", *intents]
    if len(cities) >= 2 and "compare_markets" not in intents and set(intents) <= {"latest_price"}:
        intents = ["compare_markets"]
    horizon = 4 if _has(query, ["4 weeks", "four weeks", "month"]) and "forecast" in intents else (
        2 if _has(query, ["2 weeks", "two weeks"]) else (1 if "forecast" in intents else None))
    return Understanding(intents=intents, commodity=commodities[0] if commodities else None, cities=cities,
                         price_type="retail" if _has(query, _RETAIL) else None,
                         period=period if {"history", "statistics"} & set(intents) else None,
                         horizon_weeks=horizon)


# ------------------------------------------------------------------ nodes

def suggestions(cat: CatalogView, n: int = 8) -> list[str]:
    """Commodities to offer when the question names none we know: ones with price data first."""
    return [c.name_en for c in sorted(cat.commodities, key=lambda c: not c.has_data)][:n]


def intake(state: AnalystState) -> dict:
    q = re.sub(r"\s+", " ", state["query"]).strip()[:500]
    return {"query": q, "language": state.get("language") or detect_language(q), "attempts": 0, "errors": []}


def understand(state: AnalystState, llm: BaseChatModel | None, cat: CatalogView) -> dict:
    rules = rules_understand(state["query"], cat)
    if llm is None:
        return {"understanding": rules, "understood_by": "rules"}
    try:
        u = llm.with_structured_output(Understanding).invoke(
            [SystemMessage(UNDERSTAND_SYSTEM), HumanMessage(state["query"])])
        if not isinstance(u, Understanding):
            u = Understanding.model_validate(u)
    except Exception as e:  # noqa: BLE001 - any model/parse failure -> deterministic parser
        log.warning("understand: LLM failed (%s); using rules", type(e).__name__)
        return {"understanding": rules, "understood_by": "rules", "errors": [*state.get("errors", []),
                                                                             f"understand: {type(e).__name__}"]}
    # The catalog match is more reliable than the model at spotting names it knows: fill what the model missed.
    # "out_of_scope" from the model loses to a data intent the keyword parser found ("How fresh is the AMIS data?")
    intents = u.intents
    if not intents or (set(intents) == {"out_of_scope"} and set(rules.intents) - {"out_of_scope"}):
        intents = rules.intents
    merged = u.model_copy(update={
        "intents": intents,
        "commodity": u.commodity or rules.commodity,
        "cities": u.cities or rules.cities,
        "price_type": u.price_type or rules.price_type,
        "period": u.period or rules.period,
        "horizon_weeks": u.horizon_weeks or rules.horizon_weeks,
    })
    return {"understanding": merged, "understood_by": "llm"}


_NEEDS_COMMODITY = {"latest_price", "history", "statistics", "compare_markets", "forecast"}


def resolve_entities(state: AnalystState, cat: CatalogView) -> dict:
    u = state["understanding"]
    intents = [i for i in u.intents if i != "out_of_scope"] or (["out_of_scope"] if u.intents else [])
    if not intents or intents == ["out_of_scope"]:
        if u.commodity:
            intents = ["latest_price"]
        else:
            return {"clarification": Clarification(reason="out_of_scope",
                                                   options=suggestions(cat))}

    commodity = None
    if u.commodity:
        codes = match_commodity(u.commodity, cat)
        if not codes:
            names = [c.name_en for c in cat.commodities]
            close = difflib.get_close_matches(u.commodity.title(), names, n=4, cutoff=0.6)
            return {"clarification": Clarification(reason="unknown_commodity", asked=u.commodity,
                                                   options=close or names[:8])}
        if len(codes) > 1:
            return {"clarification": Clarification(reason="ambiguous_commodity", asked=u.commodity,
                                                   options=[cat.commodity(c).name_en for c in codes])}
        commodity = cat.commodity(codes[0])
    elif _NEEDS_COMMODITY & set(intents):
        return {"clarification": Clarification(reason="missing_commodity",
                                               options=suggestions(cat))}

    city_idx = city_terms(cat)
    cities: list[str] = []
    for name in u.cities:
        code = city_idx.get(norm(name))
        if code is None:
            return {"clarification": Clarification(reason="unknown_city", asked=name,
                                                   options=[c.name_en for c in cat.cities])}
        if code not in cities:
            cities.append(code)
    defaulted = not cities
    if defaulted and (_NEEDS_COMMODITY & set(intents)):
        cities = [c.code for c in cat.cities]
    elif defaulted and "market_overview" in intents:
        cities = [cat.cities[0].code] if cat.cities else []     # one mandi (the first in the catalog), named in the answer
    order = [c.code for c in cat.cities]
    cities.sort(key=order.index)

    price_type = u.price_type or "wholesale"
    period = u.period or ("last_4_weeks" if {"history", "statistics"} & set(intents) else None)
    resolved = Resolved(
        commodity=commodity.code if commodity else None,
        commodity_name_en=commodity.name_en if commodity else None,
        commodity_name_ur=commodity.name_ur if commodity else None,
        cities=cities, markets=[m for c in cities if (m := cat.market_for(c, price_type))],
        price_type=price_type, period=period, horizon_weeks=u.horizon_weeks, cities_defaulted=defaulted)
    return {"resolved": resolved, "clarification": None,
            "understanding": u.model_copy(update={"intents": intents})}
