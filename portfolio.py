"""
portfolio.py: turns annotated trials into the portfolio views.

Pure functions only (imports config and lens, no network, no state), so
test_lens.py can check every number.

  build(trials, today) -> {"kpis", "matrix", "tas", "molecules", "accounts",
                           "biosimilars"}

Account scores (0-100) are transparent: each component is stored next to the
score and shown on the account page. Weights live in config.py.
"""

import datetime as dt
import math
from collections import Counter, defaultdict

import config
import lens

BUILD = "2026-12-06.b4"


def _date(text):
    if not text:
        return None
    for fmt, n in (("%Y-%m-%d", 10), ("%Y-%m", 7), ("%Y", 4)):
        try:
            return dt.datetime.strptime(text[:n], fmt).date()
        except ValueError:
            continue
    return None


def _days_since(text, today):
    d = _date(text)
    return (today - d).days if d else None


def _log_norm(x, top):
    if top <= 0:
        return 0.0
    return math.log1p(x) / math.log1p(top)


def is_new(trial, today, window):
    days = _days_since(trial.get("first_posted") or trial.get("start"), today)
    return days is not None and 0 <= days <= window


# ---------------------------------------------------------------------------
def build(trials, today=None):
    today = today or dt.date.today()
    trials = [t for t in trials if t.get("regions")]          # APMEA only
    return {
        "kpis": kpis(trials, today),
        "matrix": matrix(trials),
        "tas": therapy_areas(trials, today),
        "molecules": molecules(trials, today),
        "accounts": accounts(trials, today),
        "biosimilars": biosimilars(trials),
    }


def kpis(trials, today):
    mols = {t["lead_key"] for t in trials if t.get("lead_key")}
    accts = {t["account_key"] for t in trials}
    countries = {c for t in trials for c in t["countries"] if lens.regions_of_countries([c])}
    return {
        "trials": len(trials),
        "molecules": len(mols),
        "accounts": len(accts),
        "countries": len(countries),
        "new_quarter": sum(1 for t in trials if is_new(t, today, config.FRESH_WINDOW_DAYS)),
        "biosimilar_trials": sum(1 for t in trials if t["kind"] == "biosimilar"),
        "late_stage": sum(1 for t in trials if t["phase"] >= 2),
    }


def matrix(trials):
    """{ta: {region: trials, "all": trials}}. A trial counts once per region."""
    out = {ta: {r: 0 for r in lens.REGION_KEYS + ["all"]} for ta in lens.TA_KEYS}
    for t in trials:
        row = out[t["ta"]]
        row["all"] += 1
        for r in t["regions"]:
            row[r] += 1
    return out


def _phase_bucket(p):
    if p >= 3:
        return "3"
    if p >= 2:
        return "2"
    if p >= 1:
        return "1"
    return "early"


def therapy_areas(trials, today):
    out = {}
    for ta in config.THERAPY_AREAS:
        rows = [t for t in trials if t["ta"] == ta["key"]]
        sponsors = Counter()
        names = {}
        for t in rows:
            sponsors[t["account_key"]] += 1
            names.setdefault(t["account_key"], t["account_alias"] or t["sponsor"])
        out[ta["key"]] = {
            "label": ta["label"],
            "trials": len(rows),
            "molecules": len({t["lead_key"] for t in rows if t.get("lead_key")}),
            "sponsors": len(sponsors),
            "new": sum(1 for t in rows if is_new(t, today, config.FRESH_WINDOW_DAYS)),
            "biosimilar": sum(1 for t in rows if t["kind"] == "biosimilar"),
            "phase_mix": dict(Counter(_phase_bucket(t["phase"]) for t in rows)),
            "modality_mix": dict(Counter(t["modality"] for t in rows).most_common()),
            "regions": dict(Counter(r for t in rows for r in t["regions"])),
            "top_countries": Counter(c for t in rows for c in t["countries"]
                                     if lens.regions_of_countries([c])).most_common(8),
            "top_sponsors": [(names[k], lens.slug(k), n) for k, n in sponsors.most_common(10)],
        }
    return out


def molecules(trials, today):
    agg = {}
    for t in trials:
        key = t.get("lead_key")
        if not key:
            continue
        m = agg.setdefault(key, {
            "key": key, "name": t["lead"], "modality": t["modality"], "tas": [],
            "phase": 0, "phase_label": "", "sponsors": {}, "kind": "innovator",
            "reference": None, "countries": set(), "regions": set(), "trials": 0,
            "ncts": [], "new": True})
        m["trials"] += 1
        if t["ta"] not in m["tas"]:
            m["tas"].append(t["ta"])
        if t["phase"] > m["phase"]:
            m["phase"], m["phase_label"] = t["phase"], t["phase_label"]
        name = t["account_alias"] or t["sponsor"]
        m["sponsors"][t["account_key"]] = name
        if t["kind"] == "biosimilar":
            m["kind"], m["reference"] = "biosimilar", t["reference"] or m["reference"]
        m["countries"].update(c for c in t["countries"] if lens.regions_of_countries([c]))
        m["regions"].update(t["regions"])
        if len(m["ncts"]) < 12:
            m["ncts"].append(t["nct"])
        if not is_new(t, today, config.NEW_WINDOW_DAYS):
            m["new"] = False
    out = []
    for m in agg.values():
        m["countries"] = sorted(m["countries"])
        m["regions"] = [r for r in lens.REGION_KEYS if r in m["regions"]]
        m["sponsors"] = [(n, lens.slug(k)) for k, n in m["sponsors"].items()]
        out.append(m)
    out.sort(key=lambda m: (-m["phase"], -m["trials"], m["name"].lower()))
    return out


def accounts(trials, today):
    by = defaultdict(list)
    for t in trials:
        by[t["account_key"]].append(t)

    raw = []
    for key, rows in by.items():
        names = Counter(t["sponsor"] for t in rows)
        alias = next((t["account_alias"] for t in rows if t["account_alias"]), None)
        name = alias or names.most_common(1)[0][0]
        lead_mols = {}
        for t in rows:
            if t.get("lead_key"):
                cur = lead_mols.get(t["lead_key"])
                if cur is None or t["phase"] > cur["phase"]:
                    lead_mols[t["lead_key"]] = {"name": t["lead"], "phase": t["phase"],
                                                "modality": t["modality"], "ta": t["ta"],
                                                "kind": t["kind"]}
        old_mols = {t["lead_key"] for t in rows
                    if t.get("lead_key") and not is_new(t, today, config.NEW_WINDOW_DAYS)}
        new_mols = {t["lead_key"] for t in rows
                    if t.get("lead_key") and is_new(t, today, config.NEW_WINDOW_DAYS)} - old_mols
        bios = sum(1 for t in rows if t["kind"] == "biosimilar")
        generic = sum(1 for t in rows if t["kind"] == "generic")
        innov = len(rows) - bios - generic
        share = bios / len(rows)
        kind = ("Biosimilar developer" if share >= 0.5 else
                "Innovator + biosimilar" if bios >= config.MIN_BIOSIMILAR_TRIALS_FOR_LABEL else "Innovator")
        countries = sorted({c for t in rows for c in t["countries"] if lens.regions_of_countries([c])})
        partners = Counter(p for t in rows for p in t["partners"])
        raw.append({
            "key": key, "slug": lens.slug(key), "name": name,
            "global_key": lens.is_global_key(name, key),
            "kind": kind, "trials": len(rows), "innovator_trials": innov,
            "biosimilar_trials": bios, "generic_trials": generic,
            "molecules": len(lead_mols),
            "late_molecules": sum(1 for m in lead_mols.values() if m["phase"] >= 2),
            "new_trials": sum(1 for t in rows if is_new(t, today, config.NEW_WINDOW_DAYS)),
            "new_molecules": len(new_mols),
            "tas": dict(Counter(t["ta"] for t in rows).most_common()),
            "regions": dict(Counter(r for t in rows for r in t["regions"])),
            "countries": countries,
            "modalities": dict(Counter(m["modality"] for m in lead_mols.values()).most_common()),
            "late_share": sum(1 for t in rows if t["phase"] >= 2) / len(rows),
            "mrct_share": sum(1 for t in rows if t["mrct"]) / len(rows),
            "phase_mix": dict(Counter(_phase_bucket(t["phase"]) for t in rows)),
            "partners": partners.most_common(),
            "top_molecules": sorted(({"key": k, **v} for k, v in lead_mols.items()),
                                    key=lambda m: -m["phase"])[:25],
            "ncts": [t["nct"] for t in sorted(rows, key=lambda t: -t["phase"])][:60],
            "_fit": (sum(config.MODALITY_FIT.get(m["modality"], 0.5) for m in lead_mols.values())
                     / len(lead_mols)) if lead_mols else config.MODALITY_FIT["unknown"],
        })

    ranked = [a for a in raw if a["trials"] >= config.MIN_TRIALS_FOR_RANKING]
    tops = {f: max([a[f] for a in ranked] or [0]) for f in
            ("trials", "new_trials", "late_molecules", "new_molecules")}
    tops["countries"] = max([len(a["countries"]) for a in ranked] or [0])
    for a in raw:
        out_h = config.OUTSOURCING_GLOBAL_KEY if a["global_key"] else config.OUTSOURCING_OTHER
        cro = {
            "activity": _log_norm(a["trials"], tops["trials"]),
            "momentum": _log_norm(a["new_trials"], tops["new_trials"]),
            "late_phase": a["late_share"],
            "footprint": _log_norm(len(a["countries"]), tops["countries"]),
            "outsourcing": out_h,
        }
        cdmo = {
            "late_molecules": _log_norm(a["late_molecules"], tops["late_molecules"]),
            "modality_fit": a.pop("_fit"),
            "new_molecules": _log_norm(a["new_molecules"], tops["new_molecules"]),
            "outsourcing": out_h,
            "global_reach": a["mrct_share"],
        }
        cro = {k: min(1.0, v) for k, v in cro.items()}
        cdmo = {k: min(1.0, v) for k, v in cdmo.items()}
        a["components"] = {"cro": cro, "cdmo": cdmo}
        a["cro_score"] = round(100 * sum(config.CRO_WEIGHTS[k] * v for k, v in cro.items()))
        a["cdmo_score"] = round(100 * sum(config.CDMO_WEIGHTS[k] * v for k, v in cdmo.items()))
        a["score"] = round((a["cro_score"] + a["cdmo_score"]) / 2)
        a["ranked"] = a["trials"] >= config.MIN_TRIALS_FOR_RANKING
    raw.sort(key=lambda a: (not a["ranked"], -a["score"], -a["trials"], a["name"].lower()))
    for i, a in enumerate(raw, 1):
        a["rank"] = i if a["ranked"] else None
    return raw


def biosimilars(trials):
    """One row per reference biologic: how many developers are chasing it."""
    by = defaultdict(list)
    for t in trials:
        if t["kind"] == "biosimilar":
            by[t["reference"] or "unidentified reference"].append(t)
    out = []
    for ref, rows in by.items():
        devs = {}
        for t in rows:
            d = devs.setdefault(t["account_key"], {"name": t["account_alias"] or t["sponsor"],
                                                   "slug": lens.slug(t["account_key"]),
                                                   "phase": 0, "phase_label": "",
                                                   "regions": set(), "ncts": []})
            if t["phase"] >= d["phase"]:
                d["phase"], d["phase_label"] = t["phase"], t["phase_label"]
            d["regions"].update(t["regions"])
            d["ncts"].append(t["nct"])
        devlist = sorted(devs.values(), key=lambda d: -d["phase"])
        for d in devlist:
            d["regions"] = [r for r in lens.REGION_KEYS if r in d["regions"]]
        ta = config.REFERENCE_BIOLOGICS.get(ref, ("other", []))[0]
        out.append({"reference": ref, "ta": ta, "developers": len(devs),
                    "trials": len(rows), "max_phase": max(t["phase"] for t in rows),
                    "regions": dict(Counter(r for t in rows for r in t["regions"])),
                    "devs": devlist})
    out.sort(key=lambda b: (-b["developers"], -b["trials"]))
    return out


def catalysts(trials, today=None):
    """Phase 2/3 trials whose primary completion falls in the coming window:
    readouts that decide the next CRO study and the CDMO scale-up."""
    today = today or dt.date.today()
    end = today + dt.timedelta(days=config.CATALYST_WINDOW_DAYS)
    out = []
    for t in trials:
        if t.get("phase", 0) < 2 or not t.get("regions"):
            continue
        d = _date(t.get("primary_completion"))
        if not d or not (today <= d <= end):
            continue
        out.append({"date": d.isoformat(), "quarter": f"{d.year} Q{(d.month - 1) // 3 + 1}",
                    "nct": t["nct"], "title": t.get("title", ""),
                    "sponsor": t.get("account_alias") or t.get("sponsor", ""),
                    "slug": lens.slug(t["account_key"]), "lead": t.get("lead"),
                    "modality": t.get("modality"), "ta": t.get("ta"), "kind": t.get("kind"),
                    "phase_label": t.get("phase_label"), "phase": t.get("phase"),
                    "regions": t.get("regions", []), "countries": t.get("countries", []),
                    "mrct": t.get("mrct"), "enrollment": t.get("enrollment")})
    out.sort(key=lambda c: c["date"])
    return out


def markets(trials, context=None):
    """One row per APMEA country: pipeline activity joined to country context."""
    context = context or {}
    rows = {}
    for t in trials:
        for c in t.get("countries", []):
            if not lens.regions_of_countries([c]):
                continue
            r = rows.setdefault(c, {"country": c, "region": lens.regions_of_countries([c])[0],
                                    "trials": 0, "phase3": 0, "sponsors": set(), "tas": Counter(),
                                    "biosimilar": 0, "mrct": 0})
            r["trials"] += 1
            r["phase3"] += t.get("phase", 0) >= 3
            r["sponsors"].add(t["account_key"])
            r["tas"][t.get("ta")] += 1
            r["biosimilar"] += t.get("kind") == "biosimilar"
            r["mrct"] += bool(t.get("mrct"))
    out = []
    for c, r in rows.items():
        ctx = context.get(config.COUNTRY_ISO3.get(c, ""), {})
        pop = ctx.get("population")
        out.append({
            "country": c, "region": r["region"], "trials": r["trials"], "phase3": r["phase3"],
            "sponsors": len(r["sponsors"]), "biosimilar": r["biosimilar"],
            "mrct_share": r["mrct"] / r["trials"] if r["trials"] else 0,
            "top_ta": r["tas"].most_common(1)[0][0] if r["tas"] else None,
            "population_m": round(pop / 1e6, 1) if pop else None,
            "trials_per_m": round(r["trials"] / (pop / 1e6), 2) if pop else None,
            "health_spend_pc": round(ctx["health_spend_pc"]) if ctx.get("health_spend_pc") else None,
            "uhc_index": round(ctx["uhc_index"]) if ctx.get("uhc_index") is not None else None,
            "uhc_source": ctx.get("uhc_source", "World Bank" if ctx.get("uhc_index") is not None else None),
        })
    out.sort(key=lambda r: -r["trials"])
    return out
