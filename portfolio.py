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

BUILD = "2026-12-07.b8"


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
        countries = sorted({c for t in rows for c in t["countries"] if lens.regions_of_countries([c])})
        partners = Counter(p for t in rows for p in t["partners"])
        own = sum(n for p, n in partners.items() if p.startswith("Thermo Fisher"))
        rival_partners = [(p, n) for p, n in partners.most_common() if not p.startswith("Thermo Fisher")]
        demand = 0.0
        for t in rows:
            w = config.PHASE_WEIGHTS.get(t["phase"], 1.0) if t["phase"] else 0.5
            enr = min(t.get("enrollment") or 0, config.ENROLMENT_CAP) / config.ENROLMENT_CAP
            demand += w * (1 + enr) * config.PPD_TA_WEIGHTS.get(t["ta"], 0.5)
        p2_end = (today + dt.timedelta(days=config.P2_READOUT_WINDOW_DAYS))
        p3_end = (today + dt.timedelta(days=config.P3_READOUT_WINDOW_DAYS))
        def _due(t, end):
            d = _date(t.get("primary_completion"))
            return d is not None and today <= d <= end
        p2_readouts = sum(1 for t in rows if 2 <= t["phase"] < 3 and _due(t, p2_end))
        p3_readouts = sum(1 for t in rows if t["phase"] >= 3 and _due(t, p3_end))
        apac_share = sum(1 for t in rows if set(t["regions"]) & set(config.PATHEON_APAC_REGIONS)) / len(rows)
        raw.append({
            "key": key, "slug": lens.slug(key), "name": name,
            "global_key": lens.is_global_key(name, key),
            "trials": len(rows),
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
            "partners": partners.most_common(), "rival_partners": rival_partners,
            "existing_relationship": own > 0, "demand": demand,
            "p2_readouts": p2_readouts, "p3_readouts": p3_readouts, "apac_share": apac_share,
            "p3_mols": sum(1 for m in lead_mols.values() if m["phase"] >= 3),
            "p2_mols": sum(1 for m in lead_mols.values() if 2 <= m["phase"] < 3),
            "top_molecules": sorted(({"key": k, **v} for k, v in lead_mols.items()),
                                    key=lambda m: -m["phase"])[:25],
            "ncts": [t["nct"] for t in sorted(rows, key=lambda t: -t["phase"])][:60],
        })

    return score_accounts(raw)


def _segment(a):
    """(PPD outsourcing segment, Patheon make-or-buy segment)."""
    if a["global_key"]:
        return "global_key", "global_key"
    ppd = "going_global" if a["mrct_share"] >= config.GOING_GLOBAL_MRCT_SHARE else "other"
    return ppd, "other"


def score_accounts(accounts, signals=None):
    """Score every account for PPD (CRO) and Patheon (CDMO), assign each a play,
    and rank. `signals` = {slug: {"us_approvals", "recalls", "deals"}}
    from registries and news; missing signals count as none. Pure: re-running
    with new signals simply re-scores."""
    fresh = signals is not None              # a new signal set replaces the old one entirely
    signals = signals or {}
    for a in accounts:
        s = signals.get(a["slug"], {})
        for k in ("us_approvals", "recalls", "deals"):
            a[k] = s.get(k, 0 if fresh else a.get(k, 0)) or 0
        a["next_raw"] = 2 * a["p2_readouts"] + a["new_trials"]
        a["late_raw"] = a["p3_mols"] + 0.5 * a["p2_mols"]
        a["launch_raw"] = a["p3_readouts"] + 2 * a["us_approvals"]
    ranked = [a for a in accounts if a["trials"] >= config.MIN_TRIALS_FOR_RANKING]
    top = {f: max([a[f] for a in ranked] or [0]) for f in ("demand", "next_raw", "late_raw", "launch_raw")}
    top["countries"] = max([len(a["countries"]) for a in ranked] or [0])

    for a in accounts:
        seg_ppd, seg_pat = _segment(a)
        rival = bool(a.get("rival_partners"))
        win = ("existing" if a.get("existing_relationship") else "rival" if rival else "none")
        pay = "signal" if (a["deals"] or a["us_approvals"]) else "none"
        fit = (sum(config.MODALITY_FIT.get(m, 0.5) * n for m, n in a["modalities"].items())
               / max(1, sum(a["modalities"].values()))) if a["modalities"] else config.MODALITY_FIT["unknown"]
        triggers = min(1.0, config.TRIGGER_DEAL * (a["deals"] > 0 and not a["global_key"])
                       + config.TRIGGER_RECALL * (a["recalls"] > 0))
        ppd = {
            "clinical_demand": _log_norm(a["demand"], top["demand"]),
            "next_award": _log_norm(a["next_raw"], top["next_raw"]),
            "global_complexity": 0.5 * a["mrct_share"] + 0.5 * _log_norm(len(a["countries"]), top["countries"]),
            "outsourcing_need": config.PPD_OUTSOURCING[seg_ppd],
            "ability_to_pay": config.ABILITY_TO_PAY[pay],
            "winnability": config.WINNABILITY[win],
        }
        pat = {
            "late_demand": _log_norm(a["late_raw"], top["late_raw"]),
            "launch_proximity": _log_norm(a["launch_raw"], top["launch_raw"]),
            "supply_triggers": triggers,
            "modality_fit": fit,
            "make_or_buy": config.PATHEON_MAKE_OR_BUY[seg_pat],
            "global_supply": a["mrct_share"],
            "apac_proximity": a["apac_share"],
        }
        ppd = {k: round(min(1.0, max(0.0, v)), 4) for k, v in ppd.items()}
        pat = {k: round(min(1.0, max(0.0, v)), 4) for k, v in pat.items()}
        a["components"] = {"ppd": ppd, "patheon": pat}
        a["cro_score"] = round(100 * sum(config.PPD_WEIGHTS[k] * v for k, v in ppd.items()))
        a["cdmo_score"] = round(100 * sum(config.PATHEON_WEIGHTS[k] * v for k, v in pat.items()))
        a["score"] = round((a["cro_score"] + a["cdmo_score"]) / 2)
        a["segment"] = seg_ppd
        a["winnability"] = win
        # Plays: the sale each account calls for
        if a["global_key"]:
            a["ppd_play"] = config.PPD_PLAYS["global_key"]
        elif a["mrct_share"] >= config.GOING_GLOBAL_MRCT_SHARE and (a["p2_readouts"] or a["late_share"] >= 0.5):
            a["ppd_play"] = config.PPD_PLAYS["global_build"]
        elif a["mrct_share"] < config.GOING_GLOBAL_MRCT_SHARE and a["late_share"] >= 0.3:
            a["ppd_play"] = config.PPD_PLAYS["regional"]
        else:
            a["ppd_play"] = config.PPD_PLAYS["early"]
        if a["deals"] and not a["global_key"]:
            a["patheon_play"] = config.PATHEON_PLAYS["transfer"]
        elif a["recalls"]:                    # a recent US recall outranks a launch: rarer, more urgent
            a["patheon_play"] = config.PATHEON_PLAYS["quality"]
        elif a["p3_readouts"] or a["us_approvals"]:
            a["patheon_play"] = config.PATHEON_PLAYS["launch"]
        else:
            a["patheon_play"] = config.PATHEON_PLAYS["clinical"]
        a["ranked"] = a["trials"] >= config.MIN_TRIALS_FOR_RANKING
    accounts.sort(key=lambda a: (not a["ranked"], -a["score"], -a["trials"], a["name"].lower()))
    for i, a in enumerate(accounts, 1):
        a["rank"] = i if a["ranked"] else None
    return accounts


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


# ---------------------------------------------------------------------------
# Leadership board: six tiles that each answer "where is demand moving, and who
# do we call?" Pure.
# ---------------------------------------------------------------------------
def _share_shift(trials, today, key_fn, skip=()):
    """Share of new trials per key in the last BOARD_SHIFT_DAYS against the same
    window a year earlier. Shares, not counts: trials that have since finished
    drop out of the year-ago window, which would flatter raw growth."""
    w = config.BOARD_SHIFT_DAYS
    now, then = Counter(), Counter()
    n_now = n_then = 0
    for t in trials:
        days = _days_since(t.get("first_posted") or t.get("start"), today)
        if days is None:
            continue
        if 0 <= days <= w:
            bucket, n_now = now, n_now + 1
        elif 365 <= days <= 365 + w:
            bucket, n_then = then, n_then + 1
        else:
            continue
        for k in key_fn(t):
            if k not in skip:
                bucket[k] += 1
    if n_now == 0 or n_then < config.BOARD_MIN_BASE:
        return [], n_now, n_then
    rows = []
    for k in set(now) | set(then):
        a, b = now[k] / n_now, then[k] / n_then
        rows.append({"key": k, "share": a, "was": b, "pts": round(100 * (a - b), 1), "n": now[k]})
    rows.sort(key=lambda r: -r["pts"])
    return rows, n_now, n_then


def _within(text, today, days):
    d = _days_since(text, today)
    return d is not None and 0 <= d <= days


def board(trials, accounts, today=None, deals=(), recalls=(), rivals=()):
    """The six Overview tiles."""
    today = today or dt.date.today()
    trials = [t for t in trials if t.get("regions")]
    ranked = [a for a in accounts if a.get("ranked")]
    by_slug = {a["slug"]: a for a in ranked}

    def names(rows, n=3):
        return [{"slug": a["slug"], "name": a["name"]} for a in rows[:n]]

    tiles = []
    # 1. PPD: emerging sponsors going global, with a phase 2 readout due in 12 months
    build = sorted([a for a in ranked if not a["global_key"] and a.get("ppd_play") == config.PPD_PLAYS["global_build"]
                    and a.get("p2_readouts")], key=lambda a: -a["cro_score"])
    slugs = [a["slug"] for a in build]
    tiles.append({"id": "build_outs", "owner": "PPD", "value": len(build),
                  "label": "Phase 3 build-outs coming",
                  "sub": "Emerging sponsors going global, with a phase 2 readout due in 12 months: the next large CRO awards",
                  "names": names(build),
                  "link": ("accounts", {"ppd_play": config.PPD_PLAYS["global_build"], "sort": "ppd"})})
    # 2. Patheon: non-global sponsors with a phase 3 readout in 18 months, in Patheon's modalities
    launch = sorted([a for a in ranked if not a["global_key"] and a.get("p3_readouts")
                     and (a.get("components", {}).get("patheon", {}).get("modality_fit", 0) >= config.BOARD_LAUNCH_MIN_FIT)],
                    key=lambda a: -a["cdmo_score"])
    slugs_l = [a["slug"] for a in launch]
    tiles.append({"id": "launch", "owner": "Patheon", "value": len(launch),
                  "label": "Heading to launch",
                  "sub": "Emerging sponsors with a phase 3 readout in 18 months, in biologics, peptides or other core modalities: commercial supply decisions ahead",
                  "names": names(launch),
                  "link": ("accounts", {"sort": "patheon"})})
    # 3. Patheon: supply-shift triggers in the last 30 days
    why = {}
    for d in deals:
        if _within(d.get("published"), today, config.BOARD_TRIGGER_DAYS):
            for x in d.get("accounts", []):
                a = by_slug.get(x["slug"])
                if a and not a["global_key"]:
                    why.setdefault(a["slug"], []).append("licensing deal")
    for r in recalls:
        if r.get("account_slug") in by_slug and _within(r.get("date"), today, config.BOARD_TRIGGER_DAYS):
            why.setdefault(r["account_slug"], []).append("US recall")
    trig = sorted((by_slug[s] for s in why), key=lambda a: -a["cdmo_score"])
    tiles.append({"id": "triggers", "owner": "Patheon", "value": len(trig),
                  "label": "Accounts with a supply-shift trigger",
                  "sub": "Last 30 days: a licensing deal or a US recall. Each is a reason to call now",
                  "names": [{"slug": a["slug"], "name": a["name"], "why": ", ".join(sorted(set(why[a["slug"]])))}
                            for a in trig[:3]],
                  "link": ("market", {})})
    # 4. Where demand is moving: region share of new trials vs a year ago
    reg_rows, n_now, n_then = _share_shift(trials, today, lambda t: t.get("regions") or [], skip=("global",))
    tiles.append({"id": "regions", "owner": "Both", "shift": reg_rows[0] if reg_rows else None,
                  "label": "Where new trials are moving",
                  "sub": f"Share of the {n_now:,} trials registered in the last 90 days, against the same 90 days a year ago",
                  "rows": reg_rows[:2] + ([reg_rows[-1]] if len(reg_rows) > 2 else []),
                  "link": ("therapy_areas", {})})
    # 5. Fastest-growing therapy area, and where its new trials are
    ta_rows, _, _ = _share_shift(trials, today, lambda t: [t["ta"]] if t.get("ta") else [], skip=("other",))
    top_ta = ta_rows[0] if ta_rows else None
    where = None
    if top_ta:
        c = Counter(r for t in trials if t.get("ta") == top_ta["key"]
                    and _within(t.get("first_posted") or t.get("start"), today, config.BOARD_SHIFT_DAYS)
                    for r in t.get("regions", []) if r != "global")
        where = c.most_common(1)[0][0] if c else None
    tiles.append({"id": "ta", "owner": "Both", "shift": top_ta, "where": where,
                  "label": "Fastest-growing therapy area",
                  "sub": "Gain in share of new trials (last 90 days vs a year ago)",
                  "rows": ta_rows[1:3],
                  "link": ("therapy_area", {"ta": top_ta["key"]}) if top_ta else ("therapy_areas", {})})
    # 6. Rival moves in the last 30 days
    recent = [r for r in rivals if _within(r.get("published"), today, config.BOARD_TRIGGER_DAYS)]
    by_rival = Counter(r.get("rival") for r in recent if r.get("rival"))
    kinds = Counter(r.get("rival_kind") for r in recent)
    latest = sorted(recent, key=lambda r: r.get("published") or "", reverse=True)[:1]
    tiles.append({"id": "rivals", "owner": "Both", "value": len(recent),
                  "label": "Rival moves in the news",
                  "sub": f"Last 30 days: {kinds.get('CRO', 0)} CRO and {kinds.get('CDMO', 0)} CDMO stories",
                  "top": by_rival.most_common(3),
                  "latest": [{"title": r["title"], "url": r["url"]} for r in latest],
                  "link": ("market", {})})
    return {"tiles": tiles}
