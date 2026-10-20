"""Keyword research logic: report types, filters, presets and keyword rows.

Every filter is one spec applied two ways:
  1. sent to DataForSEO with the search, so it searches its whole database
  2. applied to the loaded results, so changing a filter updates the table instantly
"""

import re

import pandas as pd
import streamlit as st

import core

REPORTS = {
    "Matching terms": {
        "endpoint": "suggestions", "exact": False,
        "help": "Keywords that contain the words of your seed keyword.",
    },
    "Exact match": {
        "endpoint": "suggestions", "exact": True,
        "help": "Keywords that contain your seed as an exact phrase, in the same word order. Other words can come before or after it.",
    },
    "Related searches": {
        "endpoint": "related",
        "help": "Searches Google shows as related to your seed keyword, followed two steps out.",
    },
    "Topic ideas": {
        "endpoint": "ideas",
        "help": "Keywords from the same topic, even when they don't share your seed's words. Separate up to 20 seeds with commas.",
    },
}

ENDPOINT_PATHS = {
    "suggestions": "/v3/dataforseo_labs/google/keyword_suggestions/live",
    "related": "/v3/dataforseo_labs/google/related_keywords/live",
    "ideas": "/v3/dataforseo_labs/google/keyword_ideas/live",
}

INTENTS = ["Informational", "Navigational", "Commercial", "Transactional"]

SORTS = {
    "Highest volume": ["keyword_info.search_volume,desc"],
    "Lowest difficulty": ["keyword_properties.keyword_difficulty,asc", "keyword_info.search_volume,desc"],
    "Highest CPC": ["keyword_info.cpc,desc"],
    "Fastest growing": ["keyword_info.search_volume_trend.yearly,desc"],
    "Most relevant": None,
}

# Google Ads gives every close variant of a keyword (painting interior, interior-painting) the whole group's
# searches. With include_clickstream_data, DataForSEO also sends each keyword's own share, worked out from browsing
# (clickstream) data, at double the price. That "split" volume is the one shown, sorted and filtered on when loaded.
SPLIT = "keyword_info_normalized_with_clickstream"

SORT_COLUMNS = {
    "Highest volume": ("Volume", False),
    "Lowest difficulty": ("KD", True),
    "Highest CPC": ("CPC", False),
    "Fastest growing": ("YoY %", False),
}

SERP_FILTER_OPTIONS = {
    "AI overview": "ai_overview",
    "Featured snippet": "featured_snippet",
    "People also ask": "people_also_ask",
    "Local pack": "local_pack",
    "Images": "images",
    "Videos": "video",
    "Short videos": "short_videos",
    "Top stories": "top_stories",
    "Shopping": "shopping",
    "Knowledge panel": "knowledge_graph",
    "Discussions and forums": "discussions_and_forums",
    "Ads": "paid",
}

QUESTION_PATTERN = (
    "^(?:can|could|do|does|did|is|are|was|were|should|would|will|has|have|am) "
    "|(?:^| )(?:how|what|why|when|where|who|whom|whose|which)(?: |$)"
)

STOPWORDS = {
    "a", "an", "the", "and", "or", "for", "to", "of", "in", "on", "at", "by", "with", "from", "vs",
    "is", "are", "be", "do", "does", "can", "i", "you", "my", "your", "me", "it", "that", "this",
    "how", "what", "why", "when", "where", "who", "which", "much", "many", "get", "de", "la", "el",
    "en", "y", "para", "con",
}

FILTER_DEFAULTS = {
    "kwf_intents": [],
    "kwf_secondary": False,
    "kwf_questions": False,
    "kwf_vol_min": None,
    "kwf_vol_max": None,
    "kwf_kd": (0, 100),
    "kwf_cpc_min": None,
    "kwf_cpc_max": None,
    "kwf_words": (1, 10),
    "kwf_comp": [],
    "kwf_trend": "Any",
    "kwf_rd_max": None,
    "kwf_include": "",
    "kwf_include_mode": "Any word",
    "kwf_exclude": "",
    "kwf_serp": [],
    "kwf_serp_mode": "Has any",
    "kwf_hide_lang": False,
}

PRESETS = {
    "Quick wins": {
        "help": "KD up to 29 with at least 100 searches a month",
        "values": {"kwf_kd": (0, 29), "kwf_vol_min": 100},
    },
    "Blog topics": {
        "help": "Informational keywords with KD up to 49, a good fit for blog posts",
        "values": {"kwf_intents": ["Informational"], "kwf_kd": (0, 49)},
    },
    "Buyer keywords": {
        "help": "Commercial and transactional intent, including secondary intent",
        "values": {"kwf_intents": ["Commercial", "Transactional"], "kwf_secondary": True},
    },
    "Long tail": {
        "help": "Four or more words, KD up to 49",
        "values": {"kwf_words": (4, 10), "kwf_kd": (0, 49)},
    },
    "Rising topics": {
        "help": "Search volume growing year over year, 50+ searches",
        "values": {"kwf_trend": "Growing", "kwf_vol_min": 50},
    },
    "Local intent": {
        "help": "Keywords that mention near me, nearby or open now",
        "values": {"kwf_include": "near me, nearby, open now, closest", "kwf_include_mode": "Any word"},
    },
}


VOLUME_PRESETS = [("100,001+", 100001, None), ("10,001 to 100,000", 10001, 100000),
                  ("1,001 to 10,000", 1001, 10000), ("101 to 1,000", 101, 1000), ("11 to 100", 11, 100),
                  ("1 to 10", 1, 10)]
FILTER_KEYS = {
    "intent": ["kwf_intents", "kwf_secondary"],
    "volume": ["kwf_vol_min", "kwf_vol_max"],
    "kd": ["kwf_kd"],
    "cpc": ["kwf_cpc_min", "kwf_cpc_max"],
    "words": ["kwf_words"],
    "include": ["kwf_include", "kwf_include_mode"],
    "exclude": ["kwf_exclude"],
    "serp": ["kwf_serp", "kwf_serp_mode"],
    "more": ["kwf_comp", "kwf_trend", "kwf_rd_max", "kwf_hide_lang"],
}


def set_range(lo_key, hi_key, lo, hi, popover):
    st.session_state[lo_key] = lo
    st.session_state[hi_key] = hi
    st.session_state[popover] = False


def set_kd(lo, hi):
    st.session_state.kwf_kd = (lo, hi)
    st.session_state["pop_kd"] = False


def clear_filter(name):
    for key in FILTER_KEYS[name]:
        value = FILTER_DEFAULTS[key]
        st.session_state[key] = list(value) if isinstance(value, list) else value
    st.session_state[f"pop_{name}"] = False


def init_filter_state():
    for name, value in FILTER_DEFAULTS.items():
        if name not in st.session_state:
            st.session_state[name] = list(value) if isinstance(value, list) else value


def reset_filters():
    for name, value in FILTER_DEFAULTS.items():
        st.session_state[name] = list(value) if isinstance(value, list) else value


def apply_preset(name):
    reset_filters()
    for key, value in PRESETS[name]["values"].items():
        st.session_state[key] = list(value) if isinstance(value, list) else value
    st.session_state["pop_presets"] = False


# ---------------------------------------------------------------------------
# Spec
# ---------------------------------------------------------------------------

def clean_terms(raw):
    terms = []
    for part in (raw or "").split(","):
        term = re.sub(r"[^\w\s'&-]", "", part.lower())
        term = re.sub(r"\s+", " ", term).strip()
        if term and term not in terms:
            terms.append(term)
    return terms


def words_pattern(terms):
    return "(?:^| )(?:" + "|".join(terms) + ")(?: |$)"


def ordered(lo, hi):
    if lo is not None and hi is not None and lo > hi:
        return hi, lo
    return lo, hi


def current_spec():
    s = st.session_state
    vol_min, vol_max = ordered(s.get("kwf_vol_min"), s.get("kwf_vol_max"))
    cpc_min, cpc_max = ordered(s.get("kwf_cpc_min"), s.get("kwf_cpc_max"))
    intents = sorted(s.get("kwf_intents") or [])
    kd = tuple(s.get("kwf_kd") or (0, 100))
    words = tuple(s.get("kwf_words") or (1, 10))
    return {
        "intents": intents if 0 < len(intents) < len(INTENTS) else [],
        "secondary": bool(s.get("kwf_secondary")),
        "questions": bool(s.get("kwf_questions")),
        "vol_min": vol_min,
        "vol_max": vol_max,
        "kd_min": kd[0] if kd[0] > 0 else None,
        "kd_max": kd[1] if kd[1] < 100 else None,
        "cpc_min": cpc_min,
        "cpc_max": cpc_max,
        "words_min": words[0] if words[0] > 1 else None,
        "words_max": words[1] if words[1] < 10 else None,
        "competition": sorted(c.upper() for c in (s.get("kwf_comp") or [])),
        "trend": s.get("kwf_trend") or "Any",
        "rd_max": s.get("kwf_rd_max"),
        "include": clean_terms(s.get("kwf_include")),
        "include_mode": s.get("kwf_include_mode") or "Any word",
        "exclude": clean_terms(s.get("kwf_exclude")),
        "serp": sorted(SERP_FILTER_OPTIONS[x] for x in (s.get("kwf_serp") or []) if x in SERP_FILTER_OPTIONS),
        "serp_mode": s.get("kwf_serp_mode") or "Has any",
        "hide_lang": bool(s.get("kwf_hide_lang")),
    }


def spec_is_empty(spec):
    blank = current_spec_defaults()
    return {k: v for k, v in spec.items() if k not in ("include_mode", "serp_mode")} == \
        {k: v for k, v in blank.items() if k not in ("include_mode", "serp_mode")}


def current_spec_defaults():
    return {
        "intents": [], "secondary": False, "questions": False, "vol_min": None, "vol_max": None,
        "kd_min": None, "kd_max": None, "cpc_min": None, "cpc_max": None, "words_min": None,
        "words_max": None, "competition": [], "trend": "Any", "rd_max": None, "include": [],
        "include_mode": "Any word", "exclude": [], "serp": [], "serp_mode": "Has any", "hide_lang": False,
    }


def _range_text(lo, hi, fmt):
    if lo is not None and hi is not None:
        return f"{fmt(lo)} to {fmt(hi)}"
    if lo is not None:
        return f"{fmt(lo)}+"
    if hi is not None:
        return f"up to {fmt(hi)}"
    return ""


def filter_labels(spec):
    """Button labels for the filter bar, plus whether each filter is on."""
    def short(terms, limit=2):
        text = ", ".join(terms[:limit])
        return text + (f" +{len(terms) - limit}" if len(terms) > limit else "")

    labels = {}
    if spec["intents"]:
        labels["intent"] = (("Intent: " + spec["intents"][0]) if len(spec["intents"]) == 1
                            else f"Intent: {len(spec['intents'])}", True)
    else:
        labels["intent"] = ("Intent", False)
    vol = _range_text(spec["vol_min"], spec["vol_max"], core.fmt_compact)
    labels["volume"] = (f"Volume: {vol}" if vol else "Volume", bool(vol))
    kd = _range_text(spec["kd_min"], spec["kd_max"], lambda v: f"{v:.0f}")
    labels["kd"] = (f"KD: {kd}" if kd else "KD", bool(kd))
    cpc = _range_text(spec["cpc_min"], spec["cpc_max"], lambda v: f"${v:,.2f}")
    labels["cpc"] = (f"CPC: {cpc}" if cpc else "CPC", bool(cpc))
    words = _range_text(spec["words_min"], spec["words_max"], lambda v: f"{v:.0f}")
    labels["words"] = (f"Words: {words}" if words else "Words", bool(words))
    labels["include"] = (("Include: " + short(spec["include"])) if spec["include"] else "Include",
                         bool(spec["include"]))
    labels["exclude"] = (("Exclude: " + short(spec["exclude"])) if spec["exclude"] else "Exclude",
                         bool(spec["exclude"]))
    labels["serp"] = ((f"SERP: {spec['serp_mode'].lower()} of {len(spec['serp'])}") if spec["serp"]
                      else "SERP", bool(spec["serp"]))
    more_on = sum([spec["rd_max"] is not None, spec["hide_lang"], bool(spec["competition"]),
                   spec["trend"] != "Any"])
    labels["more"] = (f"More: {more_on} on" if more_on else "More", bool(more_on))
    return labels


# ---------------------------------------------------------------------------
# DataForSEO filters
# ---------------------------------------------------------------------------

def rule_groups(spec, endpoint, split=False):
    """Each rule: (label, conditions, how the conditions join, can DataForSEO filter it). With split volumes, the
    volume rule applies to them."""
    p = "keyword_data." if endpoint == "related" else ""
    rules = []
    if spec["intents"]:
        vals = [i.lower() for i in spec["intents"]]
        conds = [[p + "search_intent_info.main_intent", "in", vals]]
        if spec["secondary"]:
            conds += [[p + "search_intent_info.foreign_intent", "has", v] for v in vals]
        rules.append(("Intent", conds, "or", True))

    def between(label, field, lo, hi, server_ok=True):
        conds = []
        if lo is not None:
            conds.append([p + field, ">=", lo])
        if hi is not None:
            conds.append([p + field, "<=", hi])
        if conds:
            rules.append((label, conds, "and", server_ok))

    between("Volume", (SPLIT if split else "keyword_info") + ".search_volume", spec["vol_min"], spec["vol_max"])
    between("Keyword difficulty", "keyword_properties.keyword_difficulty", spec["kd_min"], spec["kd_max"])
    if spec["questions"]:
        rules.append(("Questions", [[p + "keyword", "regex", QUESTION_PATTERN]], "and", True))
    if spec["include"]:
        if spec["include_mode"] == "Any word":
            conds = [[p + "keyword", "regex", words_pattern(spec["include"])]]
        else:
            conds = [[p + "keyword", "regex", words_pattern([t])] for t in spec["include"]]
        rules.append(("Include words", conds, "and", True))
    if spec["exclude"]:
        rules.append(("Exclude words", [[p + "keyword", "not_regex", words_pattern(spec["exclude"])]], "and", True))
    between("CPC", "keyword_info.cpc", spec["cpc_min"], spec["cpc_max"])
    between("Word count", "keyword_properties.words_count", spec["words_min"], spec["words_max"],
            server_ok=endpoint != "related")
    if spec["competition"]:
        rules.append(("Competition", [[p + "keyword_info.competition_level", "in", spec["competition"]]], "and", True))
    if spec["trend"] != "Any":
        op = ">" if spec["trend"] == "Growing" else "<"
        rules.append(("Trend", [[p + "keyword_info.search_volume_trend.yearly", op, 0]], "and", True))
    if spec["serp"]:
        field = p + "serp_info.serp_item_types"
        if spec["serp_mode"] == "Has none":
            rules.append(("SERP features", [[field, "has_not", v] for v in spec["serp"]], "and", True))
        else:
            joiner = "or" if spec["serp_mode"] == "Has any" else "and"
            rules.append(("SERP features", [[field, "has", v] for v in spec["serp"]], joiner, True))
    if spec["rd_max"] is not None:
        rules.append(("Top-page RDs", [[p + "avg_backlinks_info.referring_domains", "<=", spec["rd_max"]]],
                      "and", True))
    if spec["hide_lang"]:
        rules.append(("Other-language keywords", [[p + "keyword_properties.is_another_language", "=", False]],
                      "and", True))
    return rules


def join_with(items, word):
    out = []
    for i, item in enumerate(items):
        if i:
            out.append(word)
        out.append(item)
    return out


def build_server_filters(spec, endpoint, budget=8, split=False):
    """DataForSEO accepts up to 8 filter conditions. Rules that don't fit are applied after download."""
    parts, sent, local_only = [], [], []
    for label, conds, joiner, server_ok in rule_groups(spec, endpoint, split):
        if not server_ok or len(conds) > budget:
            local_only.append(label)
            continue
        budget -= len(conds)
        sent.append(label)
        if joiner == "or" and len(conds) > 1:
            parts.append(("group", join_with(conds, "or")))
        else:
            parts.extend(("cond", c) for c in conds)
    if not parts:
        return None, sent, local_only
    if len(parts) == 1:
        kind, value = parts[0]
        return (value if kind == "group" else [value]), sent, local_only
    return join_with([value for _, value in parts], "and"), sent, local_only


def build_task(report, seeds, settings, spec, m):
    endpoint = REPORTS[report]["endpoint"]
    prefix = "keyword_data." if endpoint == "related" else ""
    task = {"location_code": m["loc_code"], "language_code": m["lang_code"], "limit": settings["rows"]}
    if endpoint == "ideas":
        task["keywords"] = seeds[:20]
    else:
        task["keyword"] = seeds[0]
        task["include_seed_keyword"] = True
    if endpoint == "suggestions":
        task["exact_match"] = REPORTS[report]["exact"]
    if endpoint == "related":
        task["depth"] = 2
    if settings["hide_variants"]:
        task["ignore_synonyms"] = True
    if settings["serp_info"] or spec["serp"]:
        task["include_serp_info"] = True
    split = bool(settings.get("split"))
    if split:
        task["include_clickstream_data"] = True
    if SORTS[settings["sort"]]:
        rules = [rule.replace("keyword_info.search_volume,", SPLIT + ".search_volume,") if split else rule
                 for rule in SORTS[settings["sort"]]]
        task["order_by"] = [prefix + rule for rule in rules]
    filters, sent, local_only = build_server_filters(spec, endpoint, split=split)
    if filters:
        task["filters"] = filters
    return ENDPOINT_PATHS[endpoint], task, sent, local_only


# ---------------------------------------------------------------------------
# Rows and instant filtering
# ---------------------------------------------------------------------------

def keyword_row(item):
    data = item.get("keyword_data") if isinstance(item.get("keyword_data"), dict) else item
    info = data.get("keyword_info") or {}
    props = data.get("keyword_properties") or {}
    intent_info = data.get("search_intent_info") or {}
    main_intent = (intent_info.get("main_intent") or "").lower() or None
    foreign = [f.lower() for f in (intent_info.get("foreign_intent") or []) if f]
    serp = data.get("serp_info")
    backlinks = data.get("avg_backlinks_info") or {}
    keyword = (data.get("keyword") or "").strip()
    # The split volume when it was loaded (see SPLIT), with Google's grouped figure kept beside it
    split = data.get(SPLIT) or {}
    has_split = split.get("search_volume") is not None
    volume_info = split if has_split else info
    monthly = sorted(
        [m for m in (volume_info.get("monthly_searches") or []) if m],
        key=lambda m: (m.get("year") or 0, m.get("month") or 0),
    )
    intents = [i.title() for i in ([main_intent] if main_intent else []) + foreign if i]
    serp_types = (serp or {}).get("serp_item_types") or []
    return {
        "Keyword": keyword,
        "Intent": intents,
        "Volume": volume_info.get("search_volume"),
        "Google volume": info.get("search_volume") if has_split else None,
        "KD": props.get("keyword_difficulty"),
        "CPC": info.get("cpc"),
        "Competition": (info.get("competition_level") or "").title() or None,
        "Words": props.get("words_count") or (len(keyword.split()) if keyword else None),
        "YoY %": (info.get("search_volume_trend") or {}).get("yearly"),
        "Trend": [m.get("search_volume") or 0 for m in monthly][-12:],
        "Top-page RDs": backlinks.get("referring_domains"),
        "SERP features": [core.SERP_FEATURE_NAMES.get(t, t.replace("_", " ").capitalize()) for t in serp_types],
        "_intent": main_intent,
        "_foreign": foreign,
        "_serp": list(serp_types),
        "_serp_loaded": serp is not None,
        "_other_lang": bool(props.get("is_another_language")),
    }


def apply_spec(df, spec):
    """Mirror of the DataForSEO filters, run on the loaded results."""
    notes = []
    if df.empty:
        return df, notes
    mask = pd.Series(True, index=df.index)
    kw = df["Keyword"].fillna("").str.lower()

    def num(col):
        return pd.to_numeric(df[col], errors="coerce")

    def between(col, lo, hi):
        values = num(col)
        result = pd.Series(True, index=df.index)
        if lo is not None:
            result &= values >= lo
        if hi is not None:
            result &= values <= hi
        return result

    if spec["intents"]:
        vals = {i.lower() for i in spec["intents"]}
        hit = df["_intent"].isin(vals)
        if spec["secondary"]:
            hit |= df["_foreign"].apply(lambda f: bool(vals & set(f or [])))
        mask &= hit
    mask &= between("Volume", spec["vol_min"], spec["vol_max"])
    mask &= between("KD", spec["kd_min"], spec["kd_max"])
    mask &= between("CPC", spec["cpc_min"], spec["cpc_max"])
    mask &= between("Words", spec["words_min"], spec["words_max"])
    if spec["questions"]:
        mask &= kw.str.contains(QUESTION_PATTERN, regex=True)
    if spec["include"]:
        if spec["include_mode"] == "Any word":
            mask &= kw.str.contains(words_pattern(spec["include"]), regex=True)
        else:
            for term in spec["include"]:
                mask &= kw.str.contains(words_pattern([term]), regex=True)
    if spec["exclude"]:
        mask &= ~kw.str.contains(words_pattern(spec["exclude"]), regex=True)
    if spec["competition"]:
        mask &= df["Competition"].fillna("").str.upper().isin(spec["competition"])
    if spec["trend"] != "Any":
        change = num("YoY %")
        mask &= (change > 0) if spec["trend"] == "Growing" else (change < 0)
    if spec["rd_max"] is not None:
        mask &= between("Top-page RDs", None, spec["rd_max"])
    if spec["hide_lang"]:
        mask &= ~df["_other_lang"].fillna(False).astype(bool)
    if spec["serp"]:
        if not df["_serp_loaded"].any():
            notes.append("The SERP features filter isn't applied here because these keywords were loaded "
                         "without SERP data. Search again to apply it.")
        else:
            wanted = set(spec["serp"])
            if spec["serp_mode"] == "Has any":
                mask &= df["_serp"].apply(lambda t: bool(wanted & set(t)))
            elif spec["serp_mode"] == "Has all":
                mask &= df["_serp"].apply(lambda t: wanted <= set(t))
            else:
                mask &= df["_serp"].apply(lambda t: not (wanted & set(t)))
    return df[mask], notes


def keyword_groups(df, seeds, top=30):
    seed_words = {w for s in seeds for w in s.lower().split()}
    counts = {}
    for keyword in df["Keyword"].fillna(""):
        for word in set(keyword.lower().split()):
            if len(word) < 3 or word in STOPWORDS or word in seed_words or word.isdigit():
                continue
            counts[word] = counts.get(word, 0) + 1
    ranked = sorted(((c, w) for w, c in counts.items() if c >= 2), key=lambda x: (-x[0], x[1]))[:top]
    return {f"{w} {c}": w for c, w in ranked}
