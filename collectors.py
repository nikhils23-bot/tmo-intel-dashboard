"""
collectors.py: runs a scan and saves data.json.

Order of a scan:
  1  Reddit starts in the background (slow by design)
  2  ClinicalTrials.gov: active industry trials at APMEA sites, annotated
     and rolled up into therapy areas, molecules, accounts, biosimilars
  3  SAVE (rule 12)
  4  news: trade press, open searches, rival searches, own-company news,
     and a news search for each top account
  5  practitioner posts
  6  SAVE
  7  model work, saving after each brief: vocabulary + near-miss rescue,
     post screening, executive summary, one brief per therapy area,
     account angles, biosimilars, market, practitioner read
"""

import datetime as dt
import json
import os
import threading
import time
import traceback
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import brain
import config
import lens
import portfolio
import registries
import streams
import trials

BUILD = "2026-12-07.b8"

DATA_FILE = os.environ.get("DATA_FILE", "data.json")
_save_lock = threading.Lock()

PROGRESS = {"running": False, "stage": "idle", "done": 0, "total": 0,
            "started": None, "finished": None, "error": None, "log": []}

TRIAL_FIELDS = ("nct", "title", "sponsor", "account_key", "account_alias", "ta", "kind",
                "reference", "lead", "lead_key", "modality", "phase", "phase_label",
                "countries", "regions", "mrct", "first_posted", "start", "status",
                "enrollment", "partners", "primary_completion")


def _now():
    return dt.datetime.now(dt.timezone.utc)


def _log(msg):
    PROGRESS["log"].append(f"{_now().strftime('%H:%M:%S')}  {msg}")
    PROGRESS["log"] = PROGRESS["log"][-100:]


def _stage(name, total=0):
    PROGRESS.update(stage=name, done=0, total=total)
    _log(f"stage: {name}")


def _tick(done, total):
    PROGRESS["done"], PROGRESS["total"] = done, total


def age_days(published):
    if not published:
        return None
    try:
        when = dt.datetime.fromisoformat(published.replace("Z", "+00:00"))
        if when.tzinfo is None:
            when = when.replace(tzinfo=dt.timezone.utc)
        return (_now() - when).total_seconds() / 86400
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Storage
# ---------------------------------------------------------------------------
_cache = {"mtime": None, "data": None}


def empty():
    return {"generated": None, "build": BUILD, "trials": [],
            "portfolio": {"kpis": {}, "matrix": {}, "tas": {}, "molecules": [],
                          "accounts": [], "biosimilars": [], "catalysts": [], "markets": []},
            "registry": {"approvals": [], "recalls": [], "edgar": [], "wiki": [], "canada": {},
                         "footprint": {}, "pubmed": {}, "accounts": {}},
            "deals": [], "connectors": [],
            "news": [], "rivals": [], "subject_news": [], "account_news": {}, "biosecure_news": [],
            "voice": [], "briefs": {"exec": None, "ta": {}, "angles": {}, "biosimilars": None,
                                    "market": None, "voice": None},
            "report": {}, "rejected": [], "totals": {}}


def load():
    try:
        mtime = os.path.getmtime(DATA_FILE)
    except OSError:
        return empty()
    if _cache["mtime"] == mtime and _cache["data"] is not None:
        return _cache["data"]
    try:
        with open(DATA_FILE, encoding="utf-8") as fh:
            data = json.load(fh)
        base = empty()
        base.update(data)
        if not isinstance(base.get("briefs"), dict) or "ta" not in base["briefs"]:
            base["briefs"] = empty()["briefs"]          # data from the old build
        if "portfolio" not in data:
            base["portfolio"] = empty()["portfolio"]
        for k, v in empty()["portfolio"].items():
            base["portfolio"].setdefault(k, v)
        for k, v in empty()["registry"].items():
            base["registry"].setdefault(k, v)
        _cache.update(mtime=mtime, data=base)
        return base
    except Exception:
        return empty()


def save(data):
    with _save_lock:
        folder = os.path.dirname(os.path.abspath(DATA_FILE))
        os.makedirs(folder, exist_ok=True)
        tmp = DATA_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, DATA_FILE)


# ---------------------------------------------------------------------------
# News helpers
# ---------------------------------------------------------------------------
def classify(item, kind, home=None, learned=(), extra_ambiguous=None):
    pts, why = lens.score(item["title"], item.get("summary", ""), item.get("source", ""),
                          learned, extra_ambiguous)
    out = dict(item, score=pts, why=why, kind=kind, home=home,
               regions=lens.route_regions(item["title"], item.get("summary", ""), home),
               topic=lens.news_topic(item["title"], item.get("summary", "")),
               rivals_named=lens.competitors_named(item["title"], item.get("summary", "")))
    return out, lens.keep(pts, kind), lens.near_miss(pts, kind)


def _dedupe(items):
    seen, out = set(), []
    for it in items:
        key = lens.normalise_title(it.get("title", "")) or it.get("url")
        if key and key not in seen:
            seen.add(key)
            out.append(it)
    return out


def _in_window(it):
    age = age_days(it.get("published"))
    return age is None or age <= config.NEWS_WINDOW_DAYS


def _recent(items):
    return sorted(items, key=lambda x: x.get("published") or "", reverse=True)


def _news_jobs():
    jobs = [("feed: " + f["name"], f["url"], f["kind"], f.get("home")) for f in config.DIRECT_FEEDS]
    for p in config.PUBLICATIONS:
        q = f"site:{p['site']}" + (" " + p["topic"] if p.get("topic") else "")
        window = config.SPECIALIST_WINDOW if p["kind"] == "specialist" else config.SEARCH_WINDOW
        jobs.append(("site: " + p["name"], streams.gn_url(q, "US", window), p["kind"], p.get("home")))
    for theme in config.GLOBAL_THEMES:
        jobs.append(("search: " + theme, streams.gn_url(theme, "US"), "search", None))
    for r in config.REGIONS:
        for theme in config.REGION_THEMES.get(r["key"], []):
            jobs.append((f"{r['key']}: {theme}", streams.gn_url(theme, r.get("edition", "US")), "search", None))
    return jobs


def _fetch_job(job):
    label, url, kind, home = job
    items, info = streams.fetch_feed(url)
    info.update(label=label, kind=kind, url=url if label.startswith("feed:") else "")
    for it in items:
        it["_kind"], it["_home"] = kind, home
        if not it.get("source") and label.startswith(("feed:", "site:")):
            it["source"] = label.split(": ", 1)[1]
    return items, info


def _collect_news():
    jobs = _news_jobs()
    _stage("news: trade press and searches", len(jobs))
    raw, report = [], []
    with ThreadPoolExecutor(max_workers=config.FEED_WORKERS) as pool:
        for i, (items, info) in enumerate(pool.map(_fetch_job, jobs), 1):
            raw += items
            report.append(info)
            _tick(i, len(jobs))
    return raw, report


def _account_query(name):
    return f'"{name}" (biotech OR pharmaceutical OR clinical OR licensing OR approval OR biosimilar)'


def _collect_account_news(accounts):
    """A news search for each of the top accounts that is not a global key account."""
    targets = [a for a in accounts if a.get("ranked") and not a["global_key"]][:config.TOP_ACCOUNTS_FOR_ANGLES]
    out = {}

    def one(a):
        items, info = streams.search_news(_account_query(a["name"]))
        first = a["name"].split()[0].lower()
        keep = []
        for it in _dedupe(items):
            if not _in_window(it) or first not in it["title"].lower():
                continue
            c, _, _ = classify(it, "search")
            if c["score"] >= config.KEEP_THRESHOLD - 3:
                keep.append(c)
        return a["slug"], _recent(keep)[:6], info

    with ThreadPoolExecutor(max_workers=config.RIVAL_WORKERS) as pool:
        for slug, items, info in pool.map(one, targets):
            out[slug] = items
    return out


# ---------------------------------------------------------------------------
# The scan
# ---------------------------------------------------------------------------
def refresh(include_voice=True, include_ai=True, claimed=False):
    """Run one full scan. `claimed` means app.py already set PROGRESS["running"]."""
    if PROGRESS["running"] and not claimed:
        return False
    PROGRESS.update(running=True, started=_now().isoformat(), finished=None, error=None, log=[])
    try:
        _refresh(include_voice, include_ai)
        _stage("done")
    except Exception as exc:
        PROGRESS["error"] = f"{type(exc).__name__}: {exc}"
        _log("FAILED: " + PROGRESS["error"])
        _log(traceback.format_exc()[-700:])
    finally:
        PROGRESS.update(running=False, finished=_now().isoformat())
    return True


def _refresh(include_voice, include_ai):
    t0 = time.time()
    report = {"trials": {}, "feeds": [], "rivals": [], "reddit": [], "youtube": [], "notes": [], "ai": {},
              "learned": [], "learned_ambiguous": {}, "screened_out": 0, "prefiltered_out": 0,
              "briefs_written": 0, "rescued": 0, "timings": {}}

    reddit_box = {"items": [], "report": []}
    reddit_thread = None
    if include_voice and config.REDDIT_ENABLED:
        def _reddit():
            try:
                reddit_box["items"], reddit_box["report"] = streams.collect_reddit_rss()
            except Exception as exc:
                reddit_box["report"] = [{"query": "-", "status": 0, "items": 0,
                                         "error": f"{type(exc).__name__}: {exc}"}]
        reddit_thread = threading.Thread(target=_reddit, daemon=True)
        reddit_thread.start()
    elif include_voice:
        report["notes"].append("Reddit switched off in config.py")

    # 2. Pipeline from ClinicalTrials.gov
    _stage("ClinicalTrials.gov: APMEA trials", sum(len(r["countries"]) for r in config.REGIONS))
    rows, report["trials"] = trials.collect(_tick)
    connectors = [{"name": "ClinicalTrials.gov v2", "used_for": "Pipeline, therapy areas, molecules, accounts, catalysts, markets",
                   "state": "live" if rows else "down",
                   "detail": f"{len(rows)} trials" if rows else "; ".join(report["trials"].get("notes", [])[-1:])}]
    _stage("annotating trials", len(rows))
    annotated = [lens.annotate_trial(r) for r in rows]
    port = portfolio.build(annotated, dt.date.today())
    slim = [{k: t.get(k) for k in TRIAL_FIELDS} for t in annotated if t.get("regions")]
    report["timings"]["trials"] = round(time.time() - t0)
    _log(f"{len(rows)} trials fetched, {len(slim)} with APMEA sites, "
         f"{len(port['accounts'])} accounts, {len(port['molecules'])} molecules")

    data = empty()
    data.update(generated=_now().isoformat(), trials=slim, portfolio=port, report=report)
    data["totals"] = {"trials": len(slim), "accounts": len(port["accounts"]),
                      "molecules": len(port["molecules"])}
    save(data)
    _log("saved pipeline data")

    # 3b. Registries and reference data, in parallel (each source paces itself)
    _stage("registries: openFDA, PubMed, SEC EDGAR, Health Canada, Wikimedia, World Bank/WHO, YouTube")
    today = dt.date.today()
    ranked = [a for a in port["accounts"] if a.get("ranked")]
    refs = [b["reference"] for b in port["biosimilars"] if b["reference"] in config.REFERENCE_BIOLOGICS]
    mols = [m for m in port["molecules"] if m["phase"] >= 2][:config.PUBMED_MOLECULES]
    jobs = {
        "approvals": lambda: registries.openfda_approvals(today),
        "recalls": lambda: registries.openfda_recalls(today),
        "footprint": lambda: registries.openfda_footprint(ranked, today),
        "pubmed": lambda: registries.pubmed_velocity(mols),
        "edgar": lambda: registries.edgar_dependence(today),
        "canada": lambda: registries.canada_biosimilars(refs),
        "wiki": lambda: registries.wiki_attention(today),
        "context": registries.country_context,
        "youtube": (lambda: streams.collect_youtube_voice()) if (include_voice and config.YOUTUBE_ENABLED)
                   else (lambda: ([], [{"query": "-", "status": "off", "items": 0, "error": "switched off"}], [])),
    }
    results = {}
    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        futures = {k: pool.submit(fn) for k, fn in jobs.items()}
        for k, f in futures.items():
            try:
                results[k] = f.result()
            except Exception as exc:
                results[k] = None
                connectors.append({"name": k, "used_for": "", "state": "down",
                                   "detail": f"{type(exc).__name__}: {str(exc)[:120]}"})
    reg = data["registry"]
    for k in ("approvals", "recalls", "edgar", "wiki", "canada", "pubmed"):
        if results.get(k):
            reg[k], st = results[k]
            connectors.append(st)
    if results.get("footprint"):
        reg["footprint"], sts = results["footprint"]
        connectors.extend(sts)
    context = {}
    if results.get("context"):
        context, sts = results["context"]
        connectors.extend(sts)
    yt_videos, yt_comments = [], []
    if results.get("youtube"):
        yt_videos, report["youtube"], yt_comments = results["youtube"]
        ok = sum(1 for r in report["youtube"] if r.get("status") == 200)
        connectors.append({"name": "YouTube Data API", "used_for": "Voice (industry videos, viewer comments)",
                           "state": "live" if ok else ("off" if report["youtube"] and report["youtube"][0].get("status") in ("off", "skipped") else "down"),
                           "detail": f"{len(yt_videos)} videos, {len(yt_comments)} comments read (text not stored)"
                                     if ok else (report["youtube"][0].get("error", "") if report["youtube"] else "")})

    # Link registry rows to accounts; enrich the portfolio views
    idx = lens.account_index(port["accounts"])
    per = {}
    for row in reg["approvals"]:
        a = lens.match_account(row["sponsor"], idx)
        if a:
            row["account_slug"], row["account_name"] = a["slug"], a["name"]
            per.setdefault(a["slug"], {"approvals": [], "recalls": []})["approvals"].append(row)
    for row in reg["recalls"]:
        a = lens.match_account(row["firm"], idx)
        if a:
            row["account_slug"], row["account_name"] = a["slug"], a["name"]
            per.setdefault(a["slug"], {"approvals": [], "recalls": []})["recalls"].append(row)
    for a in port["accounts"]:
        p = per.get(a["slug"], {})
        a["us_approvals"] = len(p.get("approvals", []))
        a["us_recalls"] = len(p.get("recalls", []))
    reg["accounts"] = per
    for m in port["molecules"]:
        if m["key"] in reg["pubmed"]:
            m["pubmed"] = reg["pubmed"][m["key"]]
    for b in port["biosimilars"]:
        if b["reference"] in reg["canada"]:
            b["canada"] = reg["canada"][b["reference"]]
    port["catalysts"] = portfolio.catalysts(slim, today)
    port["markets"] = portfolio.markets(slim, context)
    data["connectors"] = connectors
    save(data)
    _log(f"registries: {len(reg['approvals'])} US approvals, {len(reg['recalls'])} APMEA recalls, "
         f"{len(port['catalysts'])} readouts due, {len(port['markets'])} countries")

    # 4. News
    raw, report["feeds"] = _collect_news()
    raw = [r for r in _dedupe(raw) if _in_window(r)]
    news, near, rejected = [], [], []
    for it in raw:
        kind, home = it.pop("_kind", "search"), it.pop("_home", None)
        c, kept, nm = classify(it, kind, home)
        (news if kept else near if nm else rejected).append(c)

    _stage("competitor and own-company searches")
    rival_raw, report["rivals"] = streams.collect_competitors(_tick)
    rivals = []
    for it in _dedupe([r for r in rival_raw if _in_window(r)]):
        c, kept, _ = classify(it, "rival")
        if kept and it["rival"] in c["rivals_named"]:
            rivals.append(c)
    subject = []
    for q in config.SUBJECT_QUERIES:
        items, _ = streams.search_news(q)
        for it in items:
            c, kept, _ = classify(it, "search")
            if c["why"] and any(w.startswith("SUBJECT") for w in c["why"]) and _in_window(it):
                subject.append(c)

    _stage("BIOSECURE news searches")
    bios_news = []
    for q in config.BIOSECURE_NEWS_QUERIES:
        items, _ = streams.search_news(q, window=config.BIOSECURE_NEWS_WINDOW)
        for it in items:
            age = age_days(it.get("published"))
            if age is None or age <= config.BIOSECURE_NEWS_DAYS:
                bios_news.append({k: it.get(k) for k in ("title", "url", "source", "published")})

    _stage("account news", config.TOP_ACCOUNTS_FOR_ANGLES)
    account_news = _collect_account_news(port["accounts"])

    data.update(news=_recent(news), rivals=_recent(rivals), subject_news=_recent(_dedupe(subject))[:25],
                account_news=account_news,
                rejected=[{k: r.get(k) for k in ("title", "url", "source", "score", "why", "regions", "kind")}
                          for r in near + rejected][:3000])
    data["totals"].update(news=len(news), rivals=len(rivals), near_misses=len(near), raw_news=len(raw))
    ok_feeds = sum(1 for f in report["feeds"] if f.get("status") == 200 and f.get("items"))
    connectors.append({"name": "Google News RSS and trade feeds", "used_for": "CDMO & CRO market, account news, deal terms",
                       "state": "live" if ok_feeds else "down",
                       "detail": f"{ok_feeds} of {len(report['feeds'])} sources returned items"})
    deals = []
    for s_ in _recent(news + rivals):
        d = lens.parse_deal(f"{s_['title']} {s_.get('summary', '')}")
        if d:
            deals.append(dict(d, title=s_["title"], url=s_["url"], source=s_.get("source", ""),
                              published=s_.get("published", ""), regions=s_.get("regions", [])))
    data["deals"] = _dedupe(deals)[:60]
    connectors.append({"name": "Deal terms (parsed from news)", "used_for": "CDMO & CRO market, account scoring",
                       "state": "live" if news else "down", "detail": f"{len(data['deals'])} deals with stated values"})

    # Re-score accounts with registry and news signals (PPD and Patheon models)
    ranked_now = [a for a in port["accounts"] if a.get("ranked")]
    signals = {}
    def _sig(slug):
        return signals.setdefault(slug, {"us_approvals": 0, "recalls": 0, "deals": 0, "edgar": 0,
                                         "biosecure_news": 0})
    for slug, p_ in reg.get("accounts", {}).items():
        _sig(slug)["us_approvals"] = sum(1 for r in p_.get("approvals", []) if r["type"] in ("NDA", "BLA"))
        _sig(slug)["recalls"] = len(p_.get("recalls", []))
    for d in data["deals"]:
        for a in lens.account_mentions(d["title"], ranked_now):
            _sig(a["slug"])["deals"] += 1
            d.setdefault("accounts", []).append({"slug": a["slug"], "name": a["name"]})
    # BIOSECURE from news: a headline naming the account with WuXi, Asymchem/Porton or BIOSECURE
    pool = bios_news + news + rivals + [x for v in account_news.values() for x in v]
    seen, bios_hits = set(), []
    for it in pool:
        title = it.get("title") or ""
        if it.get("url") in seen or not lens.hits(title.lower(), config.BIOSECURE_TERMS):
            continue
        seen.add(it.get("url"))
        named = [a for a in lens.account_mentions(title, ranked_now)
                 if not lens.hits(a["key"], config.BIOSECURE_TERMS)]
        for a in named:
            s_ = _sig(a["slug"])
            s_["biosecure_news"] += 1
            s_.setdefault("biosecure_items", []).append(
                {"title": title, "url": it.get("url"), "source": it.get("source", ""),
                 "published": it.get("published", "")})
        if named:
            bios_hits.append({"title": title, "url": it.get("url"), "source": it.get("source", ""),
                              "published": it.get("published", ""),
                              "accounts": [{"slug": a["slug"], "name": a["name"]} for a in named]})
    data["biosecure_news"] = _recent(bios_hits)[:40]
    for e in reg.get("edgar", []):
        if e["query"] not in config.EDGAR_TRIGGER_QUERIES:
            continue
        for f in e.get("filers", []):
            a = lens.match_account(f["name"], idx)
            if a:
                _sig(a["slug"])["edgar"] += 1
                f["account_slug"], f["account_name"] = a["slug"], a["name"]
    portfolio.score_accounts(port["accounts"], signals)
    save(data)
    _log(f"accounts re-scored with signals for {len(signals)} accounts")
    _log(f"{len(raw)} news items, {len(news)} kept, {len(rivals)} competitor stories")

    # 5. Practitioner voice
    voice = []
    if reddit_thread:
        _stage("waiting for Reddit")
        reddit_thread.join(timeout=config.REDDIT_TIME_LIMIT + 120)
        report["reddit"] = reddit_box["report"]
        for v in _dedupe(reddit_box["items"]):
            ok, reason = lens.voice_prefilter(v["title"], v.get("summary", ""))
            if not ok:
                report["prefiltered_out"] += 1
                continue
            voice.append(dict(v, why=[reason], rivals_named=lens.competitors_named(v["title"], v.get("summary", "")),
                              regions=lens.route_regions(v["title"], v.get("summary", ""))))
    for v in _dedupe(yt_videos):
        ok, reason = lens.voice_prefilter(v["title"], v.get("summary", ""))
        if ok:
            regions = lens.route_regions(v["title"], v.get("summary", ""), v.get("fallback_region"))
            voice.append(dict(v, why=[reason], rivals_named=lens.competitors_named(v["title"], v.get("summary", "")),
                              regions=regions))
        else:
            report["prefiltered_out"] += 1
    ok_r = sum(1 for r in report["reddit"] if r.get("status") == 200)
    connectors.append({"name": "Reddit RSS", "used_for": "Voice",
                       "state": "live" if ok_r else ("off" if not config.REDDIT_ENABLED else "down"),
                       "detail": f"{ok_r} of {len(report['reddit'])} queries" if report["reddit"] else "not run"})
    data["voice"] = _recent(voice)
    data["totals"]["voice"] = len(voice)
    report["timings"]["pre_ai"] = round(time.time() - t0)
    save(data)
    _log("saved news and voice (before AI)")

    ai_ok = include_ai and brain.discover()
    connectors.append({"name": "Gemini (AI layer)", "used_for": "Briefs, account angles, vocabulary, post screening",
                       "state": "live" if ai_ok else ("off" if not include_ai else "down"),
                       "detail": brain.MODEL or brain.LAST_ERROR or ""})
    data["connectors"] = connectors
    if not ai_ok:
        report["notes"].append("AI skipped: " + (brain.LAST_ERROR or "switched off"))
        report["ai"] = brain.status()
        save(data)
        return

    briefs = data["briefs"]

    def done(name):
        report["briefs_written"] += 1
        save(data)
        _log(f"brief written: {name}")

    # 7a. Vocabulary + near-miss rescue (rule 15)
    _stage("learning vocabulary")
    specialist = [n["title"] for n in news if n.get("kind") == "specialist"][:config.VOCAB_SAMPLE]
    known = set(lens._COMPETITOR_TERMS) | set(config.SUBJECT_TERMS) | set(config.BANDS["SERVICES"])
    learned, amb = brain.learn_vocab(specialist, known)
    report["learned"], report["learned_ambiguous"] = learned, amb
    if learned:
        for it in near:
            base = {k: it[k] for k in ("title", "summary", "url", "source", "published") if k in it}
            c, kept, _ = classify(base, it["kind"], it.get("home"), learned, amb)
            if kept:
                c["why"].append("RESCUED")
                news.append(c)
                report["rescued"] += 1
        data["news"] = _recent(news)
        data["totals"]["news"] = len(news)
    save(data)

    # 7b. Screen practitioner posts in one pass (rule 14)
    if voice:
        _stage("screening practitioner posts")
        kept, dropped = brain.screen_voice(voice)
        report["screened_out"] = dropped
        data["voice"] = _recent(kept)
        data["totals"]["voice"] = len(kept)
        save(data)

    accounts = [a for a in port["accounts"] if a.get("ranked")]
    tas = port["tas"]

    _stage("writing briefs", 5 + sum(1 for v in tas.values() if v["trials"]))
    n = 0
    sig = []
    appr = [r for r in reg["approvals"] if r.get("account_name") and r["type"] in ("NDA", "BLA")]
    if appr:
        sig.append(f"- Original US NDA/BLA approvals for APMEA accounts (18 mo): "
                   + "; ".join(f"{r['account_name']} {r['brand']} ({r['type']}, {r['date']})" for r in appr[:8]))
    if reg["recalls"]:
        firms = Counter(r["firm"] for r in reg["recalls"]).most_common(6)
        sig.append(f"- {len(reg['recalls'])} US drug recalls by APMEA firms (12 mo); most: "
                   + ", ".join(f"{f} ({n})" for f, n in firms))
    for e in reg["edgar"][:6]:
        if e["total"]:
            sig.append(f"- {e['total']} SEC filings (12 mo) name {e['query']}; filers include "
                       + ", ".join(f["name"] for f in e["filers"][:5]))
    soon = [c for c in port["catalysts"] if c["date"] <= (today + dt.timedelta(days=180)).isoformat()]
    if soon:
        sig.append(f"- {len(soon)} phase 2/3 readouts with APMEA sites due in 6 months, e.g. "
                   + "; ".join(f"{c['sponsor']} {c['lead']} ({c['date']})" for c in soon[:6]))
    b = brain.write_exec_brief(port["kpis"], tas, accounts, data["news"], "\n".join(sig))
    if b:
        briefs["exec"] = b
        done("executive summary")
    n += 1
    _tick(n, PROGRESS["total"])

    for ta in config.THERAPY_AREAS:
        summary = tas.get(ta["key"])
        if not summary or summary["trials"] < 3:
            continue
        mols = [m for m in port["molecules"] if ta["key"] in m["tas"]][:30]
        words = [w.lower() for w in ta["terms"][:12]]
        related = [s for s in data["news"] if any(lens.hit(s["title"].lower(), w) for w in words)][:12]
        b = brain.write_ta_brief(ta["label"], summary, mols, related)
        n += 1
        _tick(n, PROGRESS["total"])
        if b:
            briefs["ta"][ta["key"]] = b
            done(ta["label"])
        elif brain.LAST_ERROR and "429" in brain.LAST_ERROR:
            report["notes"].append("stopped writing briefs: daily model quota reached")
            break

    angles = brain.write_account_angles(accounts[:config.TOP_ACCOUNTS_FOR_ANGLES])
    if angles:
        briefs["angles"] = angles
        done("account angles")
    if port["biosimilars"]:
        b = brain.write_biosimilar_brief(port["biosimilars"])
        if b:
            briefs["biosimilars"] = b
            done("biosimilars")
    b = brain.write_market_brief(data["news"], data["rivals"])
    if b:
        briefs["market"] = b
        done("market")
    if len(data["voice"]) >= 3 or yt_comments:
        b = brain.write_voice_brief(data["voice"], yt_comments)
        if b:
            briefs["voice"] = b
            done("practitioner voice")

    report["ai"] = brain.status()
    report["timings"]["total"] = round(time.time() - t0)
    save(data)
    _log(f"scan finished in {report['timings']['total']}s, {report['briefs_written']} briefs")
