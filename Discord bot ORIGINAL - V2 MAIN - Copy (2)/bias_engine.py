"""
bias_engine.py v2.0 — Full checklist processing for NQ / ES / GC macro bias.
Rules-based only. No AI opinions. No ML.

Upgrades in v2.0:
- 10-year Treasury yield confirmation layer
- Separate NQ weighting from ES (1.5x multiplier for NQ on Tier 1)
- Macro regime detection (rate-cut vs hawkish) for labor/retail secondary scoring
- Magnitude-based CPI/PCE scoring (+-1/2/3 based on miss/beat size)
- DXY confirmation layer (dollar direction -> gold + mild equity pressure)
"""

import re
from datetime import datetime, timezone
from dataclasses import dataclass, field
from news_fetcher import fetch_headlines, fetch_economic_calendar

# ===============================================================================
# Data structures
# ===============================================================================

@dataclass
class CheckItem:
    name:       str
    found:      bool  = False
    tone:       str   = ""
    note:       str   = ""
    eq_score:   int   = 0
    gold_score: int   = 0
    tier:       int   = 1
    keyword:    str   = ""


@dataclass
class YieldLayer:
    found:       bool  = False
    direction:   str   = "\u2192"
    keyword:     str   = ""
    eq_effect:   int   = 0
    gold_effect: int   = 0
    diverges:    bool  = False


@dataclass
class DXYLayer:
    found:       bool  = False
    direction:   str   = "\u2192"
    keyword:     str   = ""
    eq_effect:   int   = 0
    gold_effect: int   = 0


@dataclass
class BiasResult:
    timestamp:    datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    headlines:    list     = field(default_factory=list)
    cal_events:   list     = field(default_factory=list)

    cpi:   CheckItem = field(default_factory=lambda: CheckItem("CPI/Core CPI", tier=1))
    pce:   CheckItem = field(default_factory=lambda: CheckItem("PCE/Core PCE", tier=1))
    fomc:  CheckItem = field(default_factory=lambda: CheckItem("FOMC/Powell/Fed", tier=1))

    rate_direction: str = "\u2192"
    rate_reason:    str = "No change signal"

    risk_found:    bool = False
    risk_on:       bool = True
    volatility:    str  = "Neutral"
    risk_confirms: bool = True

    yield_layer: YieldLayer = field(default_factory=YieldLayer)
    dxy_layer:   DXYLayer   = field(default_factory=DXYLayer)

    regime:      str  = "NEUTRAL"
    regime_note: str  = ""

    secondary: list = field(default_factory=list)

    nq_score:   int = 0
    es_score:   int = 0
    gold_score: int = 0

    tier1_active: bool = False


# ===============================================================================
# Keyword maps
# ===============================================================================

CPI_KEYWORDS  = ["cpi", "core cpi", "consumer price index", "inflation data",
                 "inflation report", "price index"]
PCE_KEYWORDS  = ["pce", "core pce", "personal consumption expenditure",
                 "personal spending", "pce deflator"]
FOMC_KEYWORDS = ["fomc", "powell", "federal reserve", "fed decision",
                 "fed meeting", "rate decision", "monetary policy",
                 "interest rate decision", "central bank"]

DOVISH_WORDS  = ["cut", "cuts", "cutting", "dovish", "pause", "pausing",
                 "hold", "easing", "lower rates", "rate cut", "rate cuts",
                 "accommodative", "support growth", "below target"]
HAWKISH_WORDS = ["hike", "hikes", "hiking", "hawkish", "tighten", "tightening",
                 "raise rates", "higher for longer", "restrictive",
                 "above target", "inflation concern", "hot inflation"]

RISK_ON_WORDS  = ["rally", "surge", "risk on", "risk-on", "gains", "green",
                  "futures rise", "futures up", "optimism", "stocks up",
                  "equity gains", "market up"]
RISK_OFF_WORDS = ["selloff", "sell-off", "risk off", "risk-off", "decline",
                  "futures fall", "futures down", "fear", "crash", "plunge",
                  "stocks down", "equity falls"]
VOL_HIGH_WORDS = ["volatility spikes", "vix surges", "vix rises",
                  "uncertainty", "volatile markets"]
VOL_LOW_WORDS  = ["volatility falls", "vix falls", "calm markets",
                  "low volatility", "steady markets"]

YIELD_RISING_WORDS  = ["10-year rises", "10-year yield rises", "yields climb",
                        "yields rise", "treasury selloff", "treasury sell-off",
                        "yields surge", "10yr rises", "10yr yield up",
                        "yields higher", "bond yields rise", "yields spike",
                        "10-year up", "yield climbs", "yields jump"]
YIELD_FALLING_WORDS = ["10-year falls", "10-year yield falls", "yields fall",
                        "yields decline", "treasury rally", "yields drop",
                        "10yr falls", "10yr yield down", "yields lower",
                        "bond yields fall", "yields tumble", "10-year down",
                        "yield falls", "yields retreat"]

DXY_RISING_WORDS  = ["dxy rises", "dollar strengthens", "usd climbs",
                      "dollar rallies", "greenback rises", "dollar higher",
                      "usd higher", "dollar gains", "dollar up",
                      "usd strengthening", "dollar index rises",
                      "dollar index higher", "strong dollar"]
DXY_FALLING_WORDS = ["dxy falls", "dollar weakens", "usd falls",
                      "greenback falls", "dollar lower", "usd lower",
                      "dollar drops", "dollar down", "usd weakening",
                      "dollar index falls", "dollar index lower",
                      "weak dollar", "dollar retreats"]

SECONDARY_MAP = {
    "GDP":            ["gdp", "gross domestic product", "economic growth",
                       "q1 gdp", "q2 gdp", "q3 gdp", "q4 gdp"],
    "Retail Sales":   ["retail sales", "consumer spending", "retail data"],
    "Jobless Claims": ["jobless claims", "initial claims", "unemployment claims",
                       "weekly claims"],
    "PMI/ISM":        ["pmi", "ism", "manufacturing pmi", "services pmi",
                       "purchasing managers"],
    "Housing":        ["housing starts", "existing home sales", "new home sales",
                       "home sales", "housing data", "housing market"],
}

BULLISH_GROWTH = ["beat", "beats", "strong", "stronger", "above forecast",
                  "above expected", "better than expected", "surged",
                  "accelerated", "improved", "rose", "rose more"]
BEARISH_GROWTH = ["miss", "misses", "weak", "weaker", "below forecast",
                  "below expected", "worse than expected", "slowed",
                  "declined", "fell", "contracted", "soft"]

REGIME_SENSITIVE = {"Jobless Claims", "Retail Sales"}


# ===============================================================================
# Helpers
# ===============================================================================

def _text(h):
    return h["title"].lower()


def _match_keywords(headlines, keywords):
    for h in headlines:
        t = _text(h)
        for kw in keywords:
            if kw in t:
                return True, kw, h["title"]
    return False, "", ""


def _match_any(text, keywords):
    for kw in keywords:
        if kw in text:
            return True, kw
    return False, ""


def _parse_magnitude(val_str):
    try:
        cleaned = val_str.replace("%", "").replace("B", "").replace(",", "").strip()
        return float(cleaned)
    except (ValueError, AttributeError):
        return None


def _magnitude_score(diff):
    abs_diff = abs(diff)
    if abs_diff <= 0.1:
        return 1
    elif abs_diff <= 0.3:
        return 2
    else:
        return 3


def _actual_vs_forecast_magnitude(headlines, cal_events, keywords):
    for ev in cal_events:
        name = ev["event"].lower()
        for kw in keywords:
            if kw in name:
                a = _parse_magnitude(ev.get("actual", ""))
                f = _parse_magnitude(ev.get("forecast", ""))
                if a is not None and f is not None:
                    diff = a - f
                    mag  = _magnitude_score(diff)
                    if diff < 0:
                        return "A<F", f"Act {ev['actual']} < Fcst {ev['forecast']}", mag
                    elif diff > 0:
                        return "A>F", f"Act {ev['actual']} > Fcst {ev['forecast']}", mag
                    else:
                        return "A=F", f"Act {ev['actual']} = Fcst {ev['forecast']}", 0
    for h in headlines:
        t = _text(h)
        for kw in keywords:
            if kw in t:
                if any(w in t for w in ["below", "cool", "cooled", "eased", "miss",
                                         "lower than", "less than expected"]):
                    return "A<F", "Headline: below forecast", 1
                if any(w in t for w in ["above", "hot", "hotter", "beat",
                                         "higher than", "more than expected"]):
                    return "A>F", "Headline: above forecast", 1
    return "?", "Direction unclear", 0


def _fed_tone(headlines):
    dov_count  = 0
    hawk_count = 0
    matched_kw = ""
    for h in headlines:
        t = _text(h)
        if not any(kw in t for kw in FOMC_KEYWORDS):
            continue
        for kw in DOVISH_WORDS:
            if kw in t:
                dov_count += 1
                matched_kw = kw
        for kw in HAWKISH_WORDS:
            if kw in t:
                hawk_count += 1
                matched_kw = kw
    if dov_count > hawk_count:
        return "Dovish", matched_kw or "cut/pause"
    elif hawk_count > dov_count:
        return "Hawkish", matched_kw or "hike/tighten"
    else:
        return "Neutral", matched_kw or "\u2014"


def _risk_sentiment(headlines):
    on_count  = 0
    off_count = 0
    found     = False
    vol       = "Neutral"
    for h in headlines:
        t = _text(h)
        for kw in RISK_ON_WORDS:
            if kw in t:
                on_count += 1
                found = True
        for kw in RISK_OFF_WORDS:
            if kw in t:
                off_count += 1
                found = True
        for kw in VOL_HIGH_WORDS:
            if kw in t:
                vol = "Rising"
        for kw in VOL_LOW_WORDS:
            if kw in t:
                vol = "Falling"
    return found, on_count >= off_count, vol


def _yield_layer(headlines):
    yl = YieldLayer()
    for h in headlines:
        t = _text(h)
        hit, kw = _match_any(t, YIELD_RISING_WORDS)
        if hit:
            yl.found = True
            yl.direction = "\u2191"
            yl.keyword = kw
            yl.eq_effect = -1
            yl.gold_effect = -1
            break
        hit, kw = _match_any(t, YIELD_FALLING_WORDS)
        if hit:
            yl.found = True
            yl.direction = "\u2193"
            yl.keyword = kw
            yl.eq_effect = +1
            yl.gold_effect = +1
            break
    return yl


def _dxy_layer(headlines):
    dl = DXYLayer()
    for h in headlines:
        t = _text(h)
        hit, kw = _match_any(t, DXY_RISING_WORDS)
        if hit:
            dl.found = True
            dl.direction = "\u2191"
            dl.keyword = kw
            dl.eq_effect = -1
            dl.gold_effect = -1
            break
        hit, kw = _match_any(t, DXY_FALLING_WORDS)
        if hit:
            dl.found = True
            dl.direction = "\u2193"
            dl.keyword = kw
            dl.eq_effect = +1
            dl.gold_effect = +1
            break
    return dl


def _detect_regime(cpi, pce, fomc, rate_direction):
    cut_signals  = 0
    hawk_signals = 0
    if cpi.found:
        if cpi.tone == "Bullish":   cut_signals  += 1
        elif cpi.tone == "Bearish": hawk_signals += 1
    if pce.found:
        if pce.tone == "Bullish":   cut_signals  += 1
        elif pce.tone == "Bearish": hawk_signals += 1
    if fomc.found:
        if fomc.tone == "Dovish":   cut_signals  += 1
        elif fomc.tone == "Hawkish": hawk_signals += 1
    if rate_direction == "\u2191":   cut_signals  += 1
    elif rate_direction == "\u2193": hawk_signals += 1
    if cut_signals > hawk_signals:
        return "RATE_CUT", "Cut expectations rising \u2014 weak labor/retail = EQ bullish"
    elif hawk_signals > cut_signals:
        return "HAWKISH", "Hawkish regime \u2014 weak labor/retail = EQ bearish"
    else:
        return "NEUTRAL", "No dominant regime signal"


def _secondary_checks(headlines, cal_events, regime):
    items = []
    for name, keywords in SECONDARY_MAP.items():
        found, kw, title = _match_keywords(headlines, keywords)
        if not found:
            for ev in cal_events:
                ev_name = ev["event"].lower()
                for k in keywords:
                    if k in ev_name:
                        found = True
                        kw    = k
                        title = ev["event"]
                        break
                if found:
                    break

        item = CheckItem(name=name, tier=2, found=found, keyword=kw)

        if found:
            bull = bear = 0
            for h in headlines:
                t = _text(h)
                if any(k in t for k in keywords):
                    for w in BULLISH_GROWTH:
                        if w in t: bull += 1
                    for w in BEARISH_GROWTH:
                        if w in t: bear += 1

            growth = "Strong" if bull > bear else ("Weak" if bear > bull else "Neutral")

            if name in REGIME_SENSITIVE and regime != "NEUTRAL":
                if regime == "RATE_CUT":
                    if growth == "Weak":
                        item.tone = "Weak (Cut-Regime: EQ\u2191)"
                        item.eq_score = +1; item.gold_score = -1
                        item.note = "Weak data \u2192 cuts more likely \u2192 EQ\u2191 Gold\u2193"
                    elif growth == "Strong":
                        item.tone = "Strong (Cut-Regime: EQ\u2193)"
                        item.eq_score = -1; item.gold_score = +1
                        item.note = "Strong data \u2192 cuts less likely \u2192 EQ\u2193 Gold\u2191"
                    else:
                        item.tone = "Neutral"; item.note = "No clear signal"
                elif regime == "HAWKISH":
                    if growth == "Weak":
                        item.tone = "Weak (Hawkish-Regime: EQ\u2193)"
                        item.eq_score = -1; item.gold_score = +1
                        item.note = "Weak data in hawkish regime \u2192 EQ\u2193 Gold\u2191"
                    elif growth == "Strong":
                        item.tone = "Strong (Hawkish-Regime: EQ\u2191)"
                        item.eq_score = +1; item.gold_score = -1
                        item.note = "Strong data in hawkish regime \u2192 EQ\u2191 Gold\u2193"
                    else:
                        item.tone = "Neutral"; item.note = "No clear signal"
            else:
                if growth == "Strong":
                    item.tone = "Strong"; item.eq_score = +1; item.gold_score = -1
                    item.note = "Growth beat \u2192 EQ\u2191 Gold\u2193"
                elif growth == "Weak":
                    item.tone = "Weak"; item.eq_score = -1; item.gold_score = +1
                    item.note = "Growth miss \u2192 EQ\u2193 Gold\u2191"
                else:
                    item.tone = "Neutral"; item.note = "No clear signal"

        items.append(item)
    return items


def _rate_expectations(cpi, pce, fomc):
    signals = []
    if cpi.found:
        if cpi.tone == "Bullish":   signals.append(+1)
        elif cpi.tone == "Bearish": signals.append(-1)
    if pce.found:
        if pce.tone == "Bullish":   signals.append(+1)
        elif pce.tone == "Bearish": signals.append(-1)
    if fomc.found:
        if fomc.tone == "Dovish":   signals.append(+1)
        elif fomc.tone == "Hawkish": signals.append(-1)
    if not signals:
        return "\u2192", "No Tier 1 signal"
    total = sum(signals)
    if total > 0:
        return "\u2191", "Inflation cool / Dovish Fed \u2192 cuts more likely"
    elif total < 0:
        return "\u2193", "Hot inflation / Hawkish Fed \u2192 cuts less likely"
    else:
        return "\u2192", "Mixed Tier 1 signals"


def _label(score):
    if score >= 4:   return "Bullish", "High"
    elif score == 3: return "Bullish", "Med"
    elif score in (1, 2): return "Bullish", "Low"
    elif score == 0: return "Neutral", "\u2014"
    elif score in (-1, -2): return "Bearish", "Low"
    elif score == -3: return "Bearish", "Med"
    else:            return "Bearish", "High"


# ===============================================================================
# Main analysis runner
# ===============================================================================

def run_full_bias_analysis(lookback_hours=None):
    r = BiasResult()

    r.headlines  = fetch_headlines(lookback_hours=lookback_hours)
    r.cal_events = fetch_economic_calendar()

    found, kw, _ = _match_keywords(r.headlines, CPI_KEYWORDS)
    r.cpi.found = found; r.cpi.keyword = kw
    if found:
        r.tier1_active = True
        direction, note, mag = _actual_vs_forecast_magnitude(r.headlines, r.cal_events, CPI_KEYWORDS)
        r.cpi.note = note
        if direction == "A<F" and mag > 0:
            r.cpi.tone = "Bullish"; r.cpi.eq_score = +mag; r.cpi.gold_score = -mag
        elif direction == "A>F" and mag > 0:
            r.cpi.tone = "Bearish"; r.cpi.eq_score = -mag; r.cpi.gold_score = +mag
        else:
            r.cpi.tone = "Neutral"

    found, kw, _ = _match_keywords(r.headlines, PCE_KEYWORDS)
    r.pce.found = found; r.pce.keyword = kw
    if found:
        r.tier1_active = True
        direction, note, mag = _actual_vs_forecast_magnitude(r.headlines, r.cal_events, PCE_KEYWORDS)
        r.pce.note = note
        if direction == "A<F" and mag > 0:
            r.pce.tone = "Bullish"; r.pce.eq_score = +mag; r.pce.gold_score = -mag
        elif direction == "A>F" and mag > 0:
            r.pce.tone = "Bearish"; r.pce.eq_score = -mag; r.pce.gold_score = +mag
        else:
            r.pce.tone = "Neutral"

    found, kw, _ = _match_keywords(r.headlines, FOMC_KEYWORDS)
    r.fomc.found = found; r.fomc.keyword = kw
    if found:
        r.tier1_active   = True
        tone, matched_kw = _fed_tone(r.headlines)
        r.fomc.tone = tone; r.fomc.keyword = matched_kw
        if tone == "Dovish":
            r.fomc.eq_score = +1; r.fomc.gold_score = -1
            r.fomc.note = f"Keyword: {matched_kw}"
        elif tone == "Hawkish":
            r.fomc.eq_score = -1; r.fomc.gold_score = +1
            r.fomc.note = f"Keyword: {matched_kw}"
        else:
            r.fomc.note = f"Keyword: {matched_kw}"

    r.rate_direction, r.rate_reason = _rate_expectations(r.cpi, r.pce, r.fomc)
    r.regime, r.regime_note         = _detect_regime(r.cpi, r.pce, r.fomc, r.rate_direction)
    r.risk_found, r.risk_on, r.volatility = _risk_sentiment(r.headlines)
    r.yield_layer = _yield_layer(r.headlines)
    r.dxy_layer   = _dxy_layer(r.headlines)
    r.secondary   = _secondary_checks(r.headlines, r.cal_events, r.regime)

    es_eq   = 0
    nq_eq   = 0
    gold    = 0

    for item in [r.cpi, r.pce, r.fomc]:
        if item.found:
            es_eq += item.eq_score * 2
            nq_eq += round(item.eq_score * 2 * 1.5)
            gold  += item.gold_score * 2

    if not r.tier1_active:
        for item in r.secondary:
            if item.found:
                es_eq += item.eq_score
                nq_eq += item.eq_score
                gold  += item.gold_score

    if r.yield_layer.found:
        es_eq += r.yield_layer.eq_effect
        nq_eq += r.yield_layer.eq_effect
        gold  += r.yield_layer.gold_effect
        base_positive = (es_eq - r.yield_layer.eq_effect) > 0
        if (r.yield_layer.eq_effect < 0 and base_positive) or \
           (r.yield_layer.eq_effect > 0 and not base_positive):
            r.yield_layer.diverges = True

    if r.dxy_layer.found:
        es_eq += r.dxy_layer.eq_effect
        nq_eq += r.dxy_layer.eq_effect
        gold  += r.dxy_layer.gold_effect

    r.nq_score   = nq_eq
    r.es_score   = es_eq
    r.gold_score = gold

    if r.risk_found:
        r.risk_confirms = (r.risk_on == (r.es_score > 0))

    return r


def score_label(score):
    return _label(score)