"""
lens.py: every deterministic rule. No network, no state (apart from a regex
cache), imports nothing but `re` and `config`. test_lens.py covers it.

  News:    score(), keep(), route_regions(), news_topic(), competitors_named()
  Trials:  therapy_area(), modality(), programme_kind(), clean_molecule(),
           molecules_of(), phase_info(), country_name(), regions_of_countries(),
           sponsor_key(), annotate_trial()
  Voice:   voice_prefilter()
"""

import re

import config

BUILD = "2026-12-07.b8"

_WORD_RE = {}

REGION_KEYS = [r["key"] for r in config.REGIONS]
REGION_LABEL = {r["key"]: r["label"] for r in config.REGIONS}
TA_KEYS = [t["key"] for t in config.THERAPY_AREAS]
TA_LABEL = {t["key"]: t["label"] for t in config.THERAPY_AREAS}

THRESHOLDS = {
    "specialist": config.SPECIALIST_THRESHOLD,
    "general": config.KEEP_THRESHOLD,
    "search": config.SEARCH_THRESHOLD,
    "rival": config.RIVAL_THRESHOLD,
}
_TEXT_BANDS = ["SERVICES", "PIPELINE_EVENTS", "DEALS", "REGULATION", "FUNDING",
               "MODALITY", "BIOPHARMA_BASE", "BUSINESS_VERBS", "NOISE"]
_SOURCE_BANDS = ["REPUTABLE_PRESS", "WEAK_PUBLISHERS"]
_COMPETITOR_TERMS = [t for c in config.COMPETITORS for t in c["terms"]]

# country (lowercase) -> region key
_COUNTRY_REGION = {}
for _r in config.REGIONS:
    for _c in _r["countries"]:
        _COUNTRY_REGION[_c.lower()] = _r["key"]
_WESTERN = {c.lower() for c in config.WESTERN_MARKERS}


# ---------------------------------------------------------------------------
# Matching primitives (rules 1 and 4)
# ---------------------------------------------------------------------------
def _pattern(term):
    if term in _WORD_RE:
        return _WORD_RE[term]
    t = term.strip()
    pat = re.compile(r"(?<!\w)" + re.escape(t) + r"(?!\w)") if (len(t) <= 8 and " " not in t) else None
    _WORD_RE[term] = pat
    return pat


def _present(text, term):
    pat = _pattern(term)
    return bool(pat.search(text)) if pat is not None else term in text


def _blocked(text, term, extra=None):
    blockers = list(config.AMBIGUOUS_TERMS.get(term) or [])
    if extra and term in extra:
        blockers += list(extra[term])
    return bool(blockers) and any(b in text for b in blockers)


def hit(text, term, extra=None):
    return _present(text, term) and not _blocked(text, term, extra)


def hits(text, terms, extra=None):
    out = []
    for t in terms:
        if t not in out and hit(text, t, extra):
            out.append(t)
    return out


def _match(text, terms):
    """Brief's contract: True if any term appears. Empty list matches all."""
    if not terms:
        return True
    return any(hit(text, t) for t in terms)


# ---------------------------------------------------------------------------
# News relevance
# ---------------------------------------------------------------------------
def _band_points(weight, n):
    if n <= 0:
        return 0
    return weight if n == 1 else weight + int(weight / 2)


def score(title, summary="", source="", learned=(), extra_ambiguous=None):
    """(score, why). `why` lists the bands that fired as BAND:term."""
    text = f"{title} {summary}".lower()
    src = (source or "").lower()
    total, why = 0, []

    def add(band, found):
        nonlocal total
        if found:
            total += _band_points(config.BAND_WEIGHTS[band], len(found))
            why.append(f"{band}:{found[0]}")

    add("SUBJECT", hits(text, config.SUBJECT_TERMS, extra_ambiguous))
    add("COMPETITORS", hits(text, _COMPETITOR_TERMS, extra_ambiguous))
    for band in _TEXT_BANDS:
        add(band, hits(text, config.BANDS[band], extra_ambiguous))
    for band in _SOURCE_BANDS:
        add(band, hits(src, config.BANDS[band]) if src else [])
    if learned:
        add("LEARNED", hits(text, [t.lower() for t in learned], extra_ambiguous))
    return total, why


def threshold(kind):
    return THRESHOLDS.get(kind, config.SEARCH_THRESHOLD)


def keep(points, kind):
    return points >= threshold(kind)


def near_miss(points, kind):
    bar = threshold(kind)
    return bar - config.NEAR_MISS_MARGIN <= points < bar


def competitors_named(title, summary=""):
    text = f"{title} {summary}".lower()
    return [c["name"] for c in config.COMPETITORS if hits(text, c["terms"])]


def route_regions(title, summary="", home=None):
    """APMEA regions a story names. None named -> the publication's home region
    if it has one (rule 2), otherwise ["global"]."""
    geo = f"{title} {summary}".lower()
    found = [r["key"] for r in config.REGIONS if any(hit(geo, t) for t in r["terms"])]
    if not found and home in REGION_KEYS:
        found = [home]
    return found or ["global"]


def news_topic(title, summary=""):
    text = f"{title} {summary}".lower()
    for t in config.NEWS_TOPICS:
        if any(hit(text, term) for term in t["terms"]):
            return t["key"]
    return "other"


# ---------------------------------------------------------------------------
# Trials: therapy area, modality, programme kind
# ---------------------------------------------------------------------------
def _reference_in(text):
    """The reference biologic named in the text, if any (INN or brand)."""
    for inn, (_ta, brands) in config.REFERENCE_BIOLOGICS.items():
        if hit(text, inn) or any(hit(text, b) for b in brands):
            return inn
    return None


def therapy_area(conditions, keywords=(), title=""):
    """Primary therapy area key. First matching area in config order wins."""
    text = " ".join(list(conditions) + list(keywords) + [title]).lower()
    for ta in config.THERAPY_AREAS:
        if ta["terms"] and any(hit(text, t) for t in ta["terms"]):
            return ta["key"]
    ref = _reference_in(text)
    if ref:
        return config.REFERENCE_BIOLOGICS[ref][0]
    return "other"


_ADC_RE = re.compile(r"\b[a-z]+mab[\s-]+(" + "|".join(config.ADC_PAYLOADS) + r")\b")


def _is_originator(ref, sponsor):
    if not ref or not sponsor:
        return False
    key, alias = sponsor_key(sponsor)
    names = {key, sponsor_key(alias)[0] if alias else key}
    for orig in config.REFERENCE_ORIGINATORS.get(ref, []):
        ok = sponsor_key(orig)[0]
        if any(n == ok or n.startswith(ok + " ") for n in names if n):
            return True
    return False


def programme_kind(title, lead_text, conditions=(), sponsor="", all_text=""):
    """("biosimilar" | "generic" | "innovator", reference_inn_or_None).

    Judged on the trial TITLE and the trial's LEAD molecule (its name and
    other names) only. Backbone drugs given alongside, such as rituximab in
    R-CHOP or trastuzumab in a combination, are listed in registries with brand
    names or "or an approved biosimilar", and must not make the trial a
    biosimilar programme.

    Biosimilar when the title or the lead molecule says "biosimilar"; or the
    title or lead names the reference BRAND and the title compares; or the
    title uses an explicit equivalence design and names the reference. Never
    when the sponsor is the reference's originator, and a reference INN inside
    an ADC name (trastuzumab deruxtecan) does not count. `all_text` (every
    intervention) is used only for generic bioequivalence markers."""
    t = _ADC_RE.sub(" ", f"{title} {' '.join(conditions)}".lower())
    lead = _ADC_RE.sub(" ", (lead_text or "").lower())
    scan = f"{t} {lead}"
    ref = _reference_in(lead) or _reference_in(t)
    if ref and _is_originator(ref, sponsor):
        return "innovator", None
    if any(m in t for m in config.BIOSIMILAR_MARKERS) or any(m in lead for m in config.BIOSIMILAR_MARKERS):
        return "biosimilar", ref
    if ref:
        brands = config.REFERENCE_BIOLOGICS[ref][1]
        brand_named = any(hit(scan, b) for b in brands)
        compared = any(hit(t, w) for w in config.COMPARE_WORDS)
        if (brand_named and compared) or any(m in t for m in config.EQUIVALENCE_MARKERS):
            return "biosimilar", ref
    if any(m in f"{t} {(all_text or lead).lower()}" for m in config.GENERIC_MARKERS):
        return "generic", ref
    return "innovator", None


_SUFFIX_STOP = {"release", "disease", "base", "case", "phase", "increase", "decrease",
                "database", "purchase", "vaccine", "medicine", "routine", "baseline",
                "combine", "online", "machine", "determine", "examine", "line",
                "alfa", "beta"}


def modality(name, itype="", other_names=()):
    """Modality key for one intervention."""
    text = " ".join([name] + list(other_names)).lower()
    words = re.findall(r"[a-z][a-z\-]+", text)
    for m in config.MODALITIES:
        if any(hit(text, t) for t in m["terms"]):
            return m["key"]
        for w in words:
            w = w.strip("-")
            if w in _SUFFIX_STOP:
                continue
            for s in m["suffix"]:
                if (w == s and len(s) >= 6) or (len(w) >= len(s) + 3 and w.endswith(s)):
                    return m["key"]
    # protein suffixes that are also ordinary words: only "alfa"/"beta" after an INN
    if re.search(r"\b[a-z]{4,}(in|ase) (alfa|beta)\b", text):
        return "protein"
    return config.MODALITY_BY_TYPE.get((itype or "").upper(), config.UNKNOWN_MODALITY)


_DOSE_RE = re.compile(r"\b\d+(\.\d+)?\s?(mg|mcg|µg|ug|g|ml|iu|units?|mg/kg|%)\b.*$", re.I)
_FORM_RE = re.compile(r"\b(injection|injections|tablets?|capsules?|oral|iv|i\.v\.|sc|s\.c\.|"
                      r"subcutaneous|intravenous|infusion|solution|for injection|"
                      r"film-coated|extended[- ]release|prefilled syringe|pfs)\b", re.I)


def clean_molecule(name):
    """Normalised molecule key and display name, or (None, None) for placebo etc."""
    raw = (name or "").strip()
    low = raw.lower()
    if not low or any(n in low for n in config.NON_MOLECULES):
        return None, None
    disp = re.sub(r"\(.*?\)", " ", raw)
    disp = _DOSE_RE.sub(" ", disp)
    disp = _FORM_RE.sub(" ", disp)
    disp = re.sub(r"\s+", " ", disp).strip(" ,;:-+/")
    if len(disp) < 2:
        return None, None
    key = re.sub(r"[^a-z0-9]+", "", disp.lower())
    if not key or len(key) < 2:
        return None, None
    return key, disp


def molecules_of(interventions):
    """[{key, name, modality, type}] for the investigational interventions."""
    out, seen = [], set()
    for iv in interventions or []:
        itype = (iv.get("type") or "").upper()
        if itype and itype not in ("DRUG", "BIOLOGICAL", "GENETIC", "COMBINATION_PRODUCT"):
            continue
        key, disp = clean_molecule(iv.get("name", ""))
        if not key or key in seen:
            continue
        seen.add(key)
        out.append({"key": key, "name": disp,
                    "modality": modality(iv.get("name", ""), itype, iv.get("other") or []),
                    "type": itype, "raw": " ".join([iv.get("name", "")] + list(iv.get("other") or []))})
    return out


def lead_molecule(mols):
    """The trial's lead molecule: the first that is not an approved backbone."""
    if not mols:
        return None
    for m in mols:
        if not any(hit(m["name"].lower(), b) for b in config.BACKBONE_DRUGS):
            return m
    return mols[0]


def phase_info(phases):
    """(label, number). number is the highest phase: 0.5 = early phase 1."""
    order = {"EARLY_PHASE1": 0.5, "PHASE1": 1, "PHASE2": 2, "PHASE3": 3, "PHASE4": 4}
    vals = sorted({order[p] for p in phases or [] if p in order})
    if not vals:
        return "Not stated", 0
    labels = {0.5: "Early 1", 1: "1", 2: "2", 3: "3", 4: "4"}
    label = "Phase " + "/".join(labels[v] for v in vals)
    return label.replace("Phase Early 1", "Early phase 1"), vals[-1]


def country_name(raw):
    low = (raw or "").strip().lower()
    return config.COUNTRY_ALIASES.get(low, (raw or "").strip())


def regions_of_countries(countries):
    out = []
    for c in countries:
        r = _COUNTRY_REGION.get(country_name(c).lower())
        if r and r not in out:
            out.append(r)
    return [k for k in REGION_KEYS if k in out]


def split_apmea(countries):
    """(APMEA countries in order, number of other countries). Pages that say
    "APMEA countries" show only these, with a count of the rest."""
    inside, outside = [], 0
    for c in countries or []:
        if _COUNTRY_REGION.get(country_name(c).lower()):
            inside.append(c)
        else:
            outside += 1
    return inside, outside


def is_mrct(countries):
    return any(country_name(c).lower() in _WESTERN for c in countries)


_SPONSOR_STOP = set(config.SPONSOR_STOPWORDS)


def sponsor_key(name):
    """Cleaned account key used to merge spellings of one sponsor."""
    low = re.sub(r"\(.*?\)", " ", (name or "").lower()).replace("-", " ").replace("/", " ")
    low = low.replace("'", "").replace("\u2019", "")          # Reddy's -> reddys
    low = re.sub(r"[^a-z0-9& ]+", " ", low)
    toks = [t for t in low.split() if t not in _SPONSOR_STOP and len(t) > 1]
    key = " ".join(toks).strip() or re.sub(r"\s+", " ", low).strip()
    # alias on the full key, or on its first two / first token
    for cand in (key, " ".join(key.split()[:2]), key.split()[0] if key else ""):
        if cand in config.SPONSOR_ALIASES:
            return cand, config.SPONSOR_ALIASES[cand]
    return key, None


_GLOBAL_KEYS = []
for _g in config.GLOBAL_KEY_ACCOUNTS:
    _GLOBAL_KEYS.append((_g, sponsor_key(_g)[0]))


def is_global_key(display_name, key):
    if display_name in config.GLOBAL_KEY_ACCOUNTS:
        return True
    for g, gk in _GLOBAL_KEYS:
        if gk and (key == gk or key.startswith(gk + " ")):
            return True
    return False


def account_index(accounts):
    """{key: account} plus a two-token prefix index, for match_account()."""
    idx = {"exact": {}, "prefix": {}}
    for a in accounts:
        idx["exact"][a["key"]] = a
        p2 = " ".join(a["key"].split()[:2])
        idx["prefix"].setdefault(p2, a)
    return idx


def match_account(name, idx):
    """The APMEA account a registry name (FDA sponsor, recalling firm, NDC
    labeler) belongs to, or None. Exact cleaned key first, then a match on
    the first two words, then on the first word when it is distinctive."""
    key, alias = sponsor_key(name)
    if alias:
        key = sponsor_key(alias)[0]
    if not key:
        return None
    if key in idx["exact"]:
        return idx["exact"][key]
    p2 = " ".join(key.split()[:2])
    if len(key.split()) >= 2 and p2 in idx["prefix"]:
        return idx["prefix"][p2]
    first = key.split()[0]
    if len(first) >= 6 and first in idx["exact"]:
        return idx["exact"][first]
    return None


_SKIP_TOK = set(config.ACCOUNT_MATCH_SKIP)


def account_mentions(text, accounts):
    """Accounts named in a headline: the full cleaned name, or a distinctive
    last word (e.g. "hengrui", "bioepis"), or the alias (e.g. "MSD")."""
    low = (text or "").lower().replace("'", "")
    out = []
    for a in accounts:
        toks = a["key"].split()
        cands = [a["key"]]
        if len(toks) >= 2 and len(toks[-1]) >= 5 and toks[-1] not in _SKIP_TOK:
            cands.append(toks[-1])
        alias = (a.get("name") or "").lower()
        if alias and alias != a["key"] and len(alias) >= 3:
            cands.append(alias)
        if any(c and c not in _SKIP_TOK and len(c) >= 3 and _present(low, c) for c in cands):
            out.append(a)
    return out


_MONEY_RE = re.compile(r"(?:us)?\$\s?(\d+(?:[.,]\d+)?)\s?(billion|bn|b|million|mn|m)\b", re.I)


def parse_deal(text):
    """Deal terms from a headline or summary: {"upfront", "total"} in US$ m,
    or None. The services-side version of the GLP-1 tracker's price parser."""
    low = (text or "").lower()
    amounts = []
    for m in _MONEY_RE.finditer(low):
        val = float(m.group(1).replace(",", ""))
        unit = m.group(2)
        musd = val * 1000 if unit in ("billion", "bn", "b") else val
        amounts.append((m.start(), musd))
    if not amounts:
        return None
    upfront = None
    for pos, musd in amounts:
        window = low[max(0, pos - 40): pos + 60]
        if "upfront" in window or "up-front" in window or "up front" in window:
            upfront = musd
            break
    total = max(a for _, a in amounts)
    if upfront is None and not any(w in low for w in ("licens", "deal", "acqui", "milestone", "rights", "partnership", "agreement")):
        return None
    return {"upfront": upfront, "total": total}


def annotate_trial(t):
    """Add every derived field to a slim trial row (from trials.py). Pure."""
    ivs = t.get("interventions") or []
    iv_text = " ".join([iv.get("name", "") + " " + " ".join(iv.get("other") or []) for iv in ivs])
    mols = molecules_of(ivs)
    lead = lead_molecule(mols)
    kind, ref = programme_kind(t.get("title", ""), lead["raw"] if lead else "",
                               t.get("conditions") or [], t.get("sponsor", ""), iv_text)
    ta = therapy_area(t.get("conditions") or [], t.get("keywords") or [], t.get("title", ""))
    if ta == "other" and ref:
        ta = config.REFERENCE_BIOLOGICS[ref][0]
    mod = lead["modality"] if lead else config.UNKNOWN_MODALITY
    if kind == "biosimilar" and ref:
        mod = modality(ref)                   # a biosimilar has its reference's modality
    plabel, pnum = phase_info(t.get("phases"))
    countries = [country_name(c) for c in t.get("countries") or []]
    akey, alias = sponsor_key(t.get("sponsor", ""))
    partners = []
    collab_text = " ".join(t.get("collaborators") or []).lower()
    for c in config.COMPETITORS:
        if collab_text and hits(collab_text, c["terms"]):
            partners.append(c["name"])
    if collab_text and hits(collab_text, config.SUBJECT_TERMS):
        partners.append("Thermo Fisher (PPD/Patheon)")
    return dict(
        t, ta=ta, kind=kind, reference=ref, molecules=mols,
        lead=lead["name"] if lead else None, lead_key=lead["key"] if lead else None,
        modality=mod,
        phase_label=plabel, phase=pnum, countries=countries,
        regions=regions_of_countries(countries), mrct=is_mrct(countries),
        account_key=akey, account_alias=alias, partners=partners,
        primary_completion=t.get("primary_completion", ""),
    )


# ---------------------------------------------------------------------------
# Voice and helpers
# ---------------------------------------------------------------------------
def voice_prefilter(title, summary=""):
    text = f"{title} {summary}".lower()
    off = hits(text, config.VOICE_OFFTOPIC)
    if off:
        return False, f"off-topic:{off[0]}"
    ctx = hits(text, config.VOICE_CONTEXT)
    if not ctx:
        return False, "no industry context"
    return True, f"context:{ctx[0]}"


def normalise_title(title):
    t = (title or "").lower()
    t = re.sub(r"\s+[-|–]\s+[^-|–]{2,60}$", "", t)
    t = re.sub(r"[^a-z0-9 ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")[:80] or "x"
