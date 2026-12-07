"""
app.py: Flask routes (one linkable tab per view), diagnostics, scan lock.

Start command (Render):
  gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 600
"""

import hashlib
import hmac
import html
import math
import os
import re
import sys
import threading
import time
from collections import Counter

from flask import (Flask, abort, jsonify, redirect, render_template,
                   render_template_string, request, send_from_directory, session,
                   url_for)
from jinja2 import ChoiceLoader, FileSystemLoader
from werkzeug.exceptions import HTTPException

import brain
import collectors
import config
import lens
import portfolio
import registries
import streams
import trials

BUILD = "2026-12-07.b8"

BASE = os.path.dirname(os.path.abspath(__file__))

# Rule 17: files may be uploaded flat or in folders. Flat copies win, so an
# old file left in a templates/ folder cannot shadow a new upload.
app = Flask(__name__, static_folder=None)
app.jinja_loader = ChoiceLoader([FileSystemLoader(BASE),
                                 FileSystemLoader(os.path.join(BASE, "templates"))])
SERVABLE = {".css", ".js", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico",
            ".woff", ".woff2", ".ttf", ".webp"}

SCAN_PASSWORD = os.environ.get("SCAN_PASSWORD", "")
app.secret_key = hashlib.sha256(("tmo-intel-dashboard:" + (SCAN_PASSWORD or "unlocked")).encode()).hexdigest()
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")
MAX_WRONG, LOCKOUT_SECONDS = 5, 600
_wrong = {"count": 0, "until": 0.0}
_scan_lock = threading.Lock()

TEMPLATES = ["base.html", "overview.html", "therapy_areas.html", "therapy_area.html",
             "molecules.html", "catalysts.html", "accounts.html", "account.html", "biosimilars.html",
             "approvals.html", "markets.html", "market.html", "voice.html", "sources.html"]
EXPECTED_FILES = ["config.py", "lens.py", "portfolio.py", "trials.py", "registries.py", "collectors.py",
                  "streams.py", "brain.py", "app.py", "test_lens.py"] + TEMPLATES + \
                 ["style.css", "requirements.txt", "render.yaml"]

# Five main tabs; related pages sit under them as sub-tabs. Every page keeps
# its own address, so links stay shareable.
TAB_GROUPS = [
    ("Overview", [("overview", "Overview")]),
    ("Pipeline", [("therapy_areas", "Therapy areas"), ("molecules", "Molecules"), ("catalysts", "Readouts")]),
    ("Accounts", [("accounts", "Target accounts"), ("approvals", "US approvals & quality")]),
    ("Biosimilars", [("biosimilars", "Biosimilars")]),
    ("Market", [("market", "Competitors & deals"), ("markets", "Countries"), ("voice", "Voice")]),
]
TABS = [(ep, label) for _, subs in TAB_GROUPS for ep, label in subs] + [("sources", "Sources")]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _find_file(name):
    sub = {"html": "templates", "css": "static"}.get(name.rsplit(".", 1)[-1])
    for c in [os.path.join(BASE, name)] + ([os.path.join(BASE, sub, name)] if sub else []):
        if os.path.isfile(c):
            return c
    return None


def _stamp_of(name):
    path = _find_file(name)
    if not path:
        return None
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            m = re.search(r"BUILD\s*[=:]\s*[\"']?([0-9]{4}-[0-9]{2}-[0-9]{2}\.b\d+)", fh.read(4000))
        return m.group(1) if m else "no stamp"
    except Exception:
        return "unreadable"


def _lock_on():
    return bool(SCAN_PASSWORD)


def _unlocked():
    return not _lock_on() or session.get("scan_ok") is True


def _check_password(given):
    if time.time() < _wrong["until"]:
        return False, "Too many wrong guesses. Try again in a few minutes."
    if given and hmac.compare_digest(given.encode(), SCAN_PASSWORD.encode()):
        _wrong["count"] = 0
        return True, ""
    _wrong["count"] += 1
    if _wrong["count"] >= MAX_WRONG:
        _wrong.update(count=0, until=time.time() + LOCKOUT_SECONDS)
        return False, "Too many wrong guesses. Locked for ten minutes."
    return False, "Wrong password."


def _start_scan():
    with _scan_lock:
        if collectors.PROGRESS["running"]:
            return False
        collectors.PROGRESS.update(running=True, stage="starting")
    threading.Thread(target=collectors.refresh, kwargs={"claimed": True}, daemon=True).start()
    return True


def _ago(iso_text):
    if not iso_text:
        return "never"
    days = collectors.age_days(iso_text)
    if days is None:
        return iso_text[:10]
    if days * 24 < 1:
        return f"{int(days * 1440)} min ago"
    if days < 2:
        return f"{int(days * 24)} h ago"
    return f"{int(days)} days ago"


def _paginate(rows):
    try:
        page = max(1, int(request.args.get("page", 1)))
    except ValueError:
        page = 1
    pages = max(1, math.ceil(len(rows) / config.PAGE_ROWS))
    page = min(page, pages)
    start = (page - 1) * config.PAGE_ROWS
    return rows[start:start + config.PAGE_ROWS], page, pages


def _args(*names):
    return {n: (request.args.get(n) or "").strip() for n in names}


def _qs(**changes):
    """Current query string with some values changed (for filter links)."""
    args = {k: v for k, v in request.args.items() if v}
    for k, v in changes.items():
        if v in (None, ""):
            args.pop(k, None)
        else:
            args[k] = v
    if "page" not in changes:
        args.pop("page", None)
    return "?" + "&".join(f"{k}={v}" for k, v in args.items()) if args else "?"


app.jinja_env.filters["ago"] = _ago
app.jinja_env.filters["date"] = lambda s: (s or "")[:10]
def _day_month(s):
    try:
        import datetime as _dt
        return _dt.date.fromisoformat((s or "")[:10]).strftime("%d %b").lstrip("0")
    except ValueError:
        return s or ""


app.jinja_env.filters["daymonth"] = _day_month
app.jinja_env.filters["pct"] = lambda x: f"{(x or 0) * 100:.0f}%"
app.jinja_env.filters["num"] = lambda x: f"{x:,}" if isinstance(x, int) else x
_COUNTRY_SHOW = {"Korea, Republic of": "South Korea"}
def _apmea_countries(cs):
    """APMEA countries only, then "+N outside APMEA" (the Also US/Europe column covers the rest)."""
    inside, outside = lens.split_apmea(cs)
    text = ", ".join(_COUNTRY_SHOW.get(c, c) for c in inside) or "none"
    return text + (f" (+{outside} outside APMEA)" if outside else "")


app.jinja_env.filters["countries"] = _apmea_countries
app.jinja_env.filters["labels"] = lambda keys, m: [m.get(k, k) for k in (keys or [])]


@app.context_processor
def _globals():
    return {"BUILD": BUILD, "REGIONS": config.REGIONS, "TAS": config.THERAPY_AREAS,
            "REGION_LABEL": lens.REGION_LABEL, "TA_LABEL": lens.TA_LABEL,
            "MOD_LABEL": config.MODALITY_LABELS, "MODALITIES": config.MODALITIES,
            "TOPICS": config.NEWS_TOPICS, "TABS": TABS, "TAB_GROUPS": TAB_GROUPS,
            "PROGRESS": collectors.PROGRESS, "LOCK_ON": _lock_on(), "qs": _qs,
            "PPD_W": config.PPD_WEIGHTS, "PATHEON_W": config.PATHEON_WEIGHTS,
            "PPD_PLAYS": config.PPD_PLAYS, "PATHEON_PLAYS": config.PATHEON_PLAYS}


@app.before_request
def _auto_scan():
    """Free Render wipes data.json on restart; rebuild on the next Overview visit."""
    if request.endpoint != "overview" or os.environ.get("AUTO_SCAN", "1") == "0":
        return
    if not os.path.exists(collectors.DATA_FILE) and not collectors.PROGRESS["running"]:
        _start_scan()


def _page(template, tab, **kw):
    data = collectors.load()
    return render_template(template, tab=tab, data=data, port=data["portfolio"],
                           briefs=data["briefs"], **kw)


# ---------------------------------------------------------------------------
# Tabs
# ---------------------------------------------------------------------------
@app.route("/")
def overview():
    """The CXO landing page: headline, priorities, where to play, who to target, what to watch."""
    import datetime as _dt
    data = collectors.load()
    port, reg = data["portfolio"], data.get("registry", {})
    k = port.get("kpis") or {}
    today = _dt.date.today()
    cats = port.get("catalysts", [])
    d90, d180 = (today + _dt.timedelta(days=90)).isoformat(), (today + _dt.timedelta(days=180)).isoformat()
    soon = [c for c in cats if c["date"] <= d90]            # catalysts are already in date order
    p3 = [c for c in soon if (c.get("phase") or 0) >= 3]
    soon = sorted((p3 + [c for c in soon if c not in p3])[:6], key=lambda c: c["date"])
    ranked = [a for a in port.get("accounts", []) if a.get("ranked")]
    tas = port.get("tas", {})
    where = []
    for ta in config.THERAPY_AREAS:
        t = tas.get(ta["key"])
        if not t or not t["trials"] or ta["key"] == "other":
            continue
        reg_n = t.get("regions", {})
        tot_assign = sum(reg_n.values()) or 1
        pm = t.get("phase_mix", {})
        where.append({"key": ta["key"], "label": ta["label"], "total": t["trials"], "new": t["new"],
                      "late_pct": (pm.get("2", 0) + pm.get("3", 0)) / t["trials"],
                      "segs": [(r["key"], reg_n.get(r["key"], 0), reg_n.get(r["key"], 0) / tot_assign)
                               for r in config.REGIONS if reg_n.get(r["key"])]})
    where.sort(key=lambda w: -w["total"])
    peak = max([w["total"] for w in where] or [1])
    conns = data.get("connectors", [])
    eb = (data.get("briefs") or {}).get("exec") or {}
    headline = eb.get("headline") or (eb.get("read", "").split(". ")[0].rstrip(".") + "." if eb.get("read") else "")
    approvals = [r for r in reg.get("approvals", []) if r.get("account_slug") and r["type"] in ("NDA", "BLA")]
    recalls = reg.get("recalls", [])
    board = data.get("board") or {}
    tiles = []
    for t in board.get("tiles", []):
        t = dict(t)
        ep, params = t.get("link") or ("overview", {})
        try:
            t["href"] = url_for(ep, **params)
        except Exception:
            t["href"] = url_for("overview")
        tiles.append(t)
    return _page("overview.html", "overview", k=k, headline=headline, eb=eb, tiles=tiles,
                 late_pct=(k.get("late_stage", 0) / k["trials"]) if k.get("trials") else 0,
                 readouts_6m=sum(1 for c in cats if c["date"] <= d180), readouts_3m=sum(1 for c in cats if c["date"] <= d90),
                 soon=soon, where=where, peak=peak, ranked_n=len(ranked),
                 cro_top=sorted([a for a in ranked if not a["global_key"]], key=lambda a: -a["cro_score"])[:5],
                 cdmo_top=sorted(ranked, key=lambda a: -a["cdmo_score"])[:5],
                 key_accounts=sorted([a for a in ranked if a["global_key"]], key=lambda a: -a["cro_score"])[:4],
                 approvals=approvals, recall_n=len(recalls),
                 recall_firms=Counter(r["firm"] for r in recalls).most_common(3),
                 deals=data.get("deals", [])[:3], rivals=data.get("rivals", [])[:4],
                 conns_live=sum(1 for c in conns if c.get("state") == "live"), conns_total=len(conns),
                 week=today.strftime("%d %b %Y"))


@app.route("/therapy-areas")
def therapy_areas():
    port = collectors.load()["portfolio"]
    peak = max([v for row in (port.get("matrix") or {}).values() for kk, v in row.items() if kk != "all"] or [1]) or 1
    return _page("therapy_areas.html", "therapy_areas", peak=peak)


@app.route("/therapy-areas/<ta>")
def therapy_area(ta):
    if ta not in lens.TA_LABEL:
        abort(404)
    f = _args("region")
    data = collectors.load()
    port = data["portfolio"]
    mols = [m for m in port.get("molecules", []) if ta in m["tas"]
            and (not f["region"] or f["region"] in m["regions"])]
    rows = [t for t in data.get("trials", []) if t["ta"] == ta
            and (not f["region"] or f["region"] in t["regions"])]
    names = {}
    for t in rows:
        names.setdefault(t["account_key"], t["account_alias"] or t["sponsor"])
    sponsors = [(names[k], lens.slug(k), n) for k, n in Counter(t["account_key"] for t in rows).most_common(15)]
    modal = Counter(t["modality"] for t in rows).most_common()
    phases = Counter(("3" if t["phase"] >= 3 else "2" if t["phase"] >= 2 else "1" if t["phase"] >= 1 else "early")
                     for t in rows)
    page_rows, page, pages = _paginate(mols)
    words = [w.lower() for w in next(x for x in config.THERAPY_AREAS if x["key"] == ta)["terms"][:12]]
    news = [s for s in data.get("news", []) if words and any(lens.hit(s["title"].lower(), w) for w in words)][:10]
    return _page("therapy_area.html", "therapy_areas", ta=ta, f=f, mols=page_rows, mol_total=len(mols),
                 page=page, pages=pages, trials_n=len(rows), sponsors=sponsors, sponsors_total=len(names), modal=modal,
                 phases=phases, news=news, summary=port.get("tas", {}).get(ta))


def _phase_ok(m, want):
    if not want:
        return True
    try:
        return m["phase"] >= float(want)
    except ValueError:
        return True


@app.route("/molecules")
def molecules():
    f = _args("ta", "region", "phase", "modality", "kind", "q")
    rows = [m for m in collectors.load()["portfolio"].get("molecules", [])
            if (not f["ta"] or f["ta"] in m["tas"])
            and (not f["region"] or f["region"] in m["regions"])
            and _phase_ok(m, f["phase"])
            and (not f["modality"] or m["modality"] == f["modality"])
            and (not f["kind"] or m["kind"] == f["kind"])
            and (not f["q"] or f["q"].lower() in (m["name"] + " " + " ".join(n for n, _ in m["sponsors"])).lower())]
    page_rows, page, pages = _paginate(rows)
    return _page("molecules.html", "molecules", f=f, rows=page_rows, total=len(rows), page=page, pages=pages)


@app.route("/catalysts")
def catalysts():
    f = _args("ta", "region", "months")
    rows = collectors.load()["portfolio"].get("catalysts", [])
    try:
        months = int(f["months"]) if f["months"] else 18
    except ValueError:
        months = 18
    import datetime as _dt
    limit = (_dt.date.today() + _dt.timedelta(days=int(months * 30.5))).isoformat()
    rows = [c for c in rows if c["date"] <= limit and (not f["ta"] or c["ta"] == f["ta"])
            and (not f["region"] or f["region"] in c["regions"])]
    by_q = Counter(c["quarter"] for c in rows)
    page_rows, page, pages = _paginate(rows)
    return _page("catalysts.html", "catalysts", f=f, rows=page_rows, total=len(rows), page=page,
                 pages=pages, by_q=sorted(by_q.items()), months=months)


@app.route("/approvals")
def approvals():
    f = _args("scope", "type", "region")
    reg = collectors.load()["registry"]
    rows = [r for r in reg.get("approvals", [])
            if (f["scope"] != "apmea" or r.get("account_slug"))
            and (not f["type"] or r["type"] == f["type"])]
    if not f["type"] and f["scope"] != "apmea":
        rows = [r for r in rows if r["type"] in ("NDA", "BLA") or r.get("account_slug")]
    recalls = [r for r in reg.get("recalls", []) if not f["region"] or r.get("region") == f["region"]]
    firms = Counter(r["firm"] for r in recalls).most_common(12)
    anda = Counter(r.get("account_name") for r in reg.get("approvals", []) if r["type"] == "ANDA" and r.get("account_name"))
    return _page("approvals.html", "approvals", f=f, rows=rows[:200], total=len(rows), recalls=recalls[:150],
                 recall_total=len(recalls), firms=firms, anda=anda.most_common(15))


@app.route("/markets")
def markets():
    f = _args("region", "sort")
    rows = [r for r in collectors.load()["portfolio"].get("markets", []) if not f["region"] or r["region"] == f["region"]]
    key = f["sort"] if f["sort"] in ("trials", "phase3", "sponsors", "trials_per_m", "population_m",
                                      "health_spend_pc", "uhc_index") else "trials"
    rows = sorted(rows, key=lambda r: -(r.get(key) or 0))
    return _page("markets.html", "markets", f=f, rows=rows, sort=key)


@app.route("/accounts")
def accounts():
    f = _args("region", "ta", "segment", "sort", "q", "ppd_play", "patheon_play")
    rows = [a for a in collectors.load()["portfolio"].get("accounts", []) if a.get("ranked")
            and (not f["region"] or f["region"] in a["regions"])
            and (not f["ta"] or f["ta"] in a["tas"])
            and (f["segment"] != "regional" or not a["global_key"])
            and (f["segment"] != "global" or a["global_key"])
            and (not f["q"] or f["q"].lower() in a["name"].lower())
            and (not f["ppd_play"] or a.get("ppd_play") == f["ppd_play"])
            and (not f["patheon_play"] or a.get("patheon_play") == f["patheon_play"])]
    key = {"ppd": "cro_score", "patheon": "cdmo_score", "cro": "cro_score", "cdmo": "cdmo_score",
           "trials": "trials"}.get(f["sort"], "score")
    rows = sorted(rows, key=lambda a: -a[key])
    page_rows, page, pages = _paginate(rows)
    return _page("accounts.html", "accounts", f=f, rows=page_rows, total=len(rows), page=page, pages=pages)


@app.route("/accounts/<slug>")
def account(slug):
    data = collectors.load()
    acct = next((a for a in data["portfolio"].get("accounts", []) if a["slug"] == slug), None)
    if not acct:
        abort(404)
    rows = sorted((t for t in data.get("trials", []) if t["account_key"] == acct["key"]),
                  key=lambda t: (-t["phase"], t.get("first_posted") or ""))
    reg = data.get("registry", {})
    return _page("account.html", "accounts", a=acct, rows=rows[:120],
                 news=data.get("account_news", {}).get(slug, []),
                 regacct=reg.get("accounts", {}).get(slug, {}), foot=reg.get("footprint", {}).get(slug),
                 cats=[c for c in data["portfolio"].get("catalysts", []) if c["slug"] == slug][:20],
                 angle=data["briefs"].get("angles", {}).get(slug))


@app.route("/biosimilars")
def biosimilars():
    f = _args("region", "ta")
    rows = [b for b in collectors.load()["portfolio"].get("biosimilars", [])
            if (not f["region"] or f["region"] in b["regions"]) and (not f["ta"] or b["ta"] == f["ta"])]
    return _page("biosimilars.html", "biosimilars", f=f, rows=rows)


@app.route("/market")
def market():
    f = _args("topic", "region")
    data = collectors.load()
    news = [s for s in data.get("news", []) if (not f["topic"] or s.get("topic") == f["topic"])
            and (not f["region"] or f["region"] in s.get("regions", []))]
    rivals = data.get("rivals", [])
    by_kind = {k: [r for r in rivals if r.get("rival_kind") == k][:15] for k in ("CDMO", "CRO")}
    counts = Counter(r["rival"] for r in rivals)
    reg = data.get("registry", {})
    wiki = [w for w in reg.get("wiki", []) if w.get("last30") is not None]
    return _page("market.html", "market", f=f, news=news[:config.MAX_PANEL_STORIES], news_total=len(news),
                 by_kind=by_kind, counts=counts.most_common(), subject=data.get("subject_news", []),
                 edgar=reg.get("edgar", []), wiki=sorted(wiki, key=lambda w: -w["last30"]),
                 deals=data.get("deals", [])[:25])


@app.route("/voice")
def voice():
    return _page("voice.html", "voice", posts=collectors.load().get("voice", [])[:80])


@app.route("/sources")
def sources():
    data = collectors.load()
    rep = data.get("report") or {}
    feeds = rep.get("feeds", [])
    dead = [x for x in feeds if x.get("status") != 200 or not x.get("items")]
    return _page("sources.html", "sources", rep=rep, feeds=feeds, dead=dead, ai=brain.status(),
                 conns=data.get("connectors", []))


# ---------------------------------------------------------------------------
# Scan control (rule 20)
# ---------------------------------------------------------------------------
LOCK_FORM = """{% extends "base.html" %}{% block content %}
<section class="panel narrow"><h2>Run a scan</h2>
<p>A scan takes about 15 minutes and uses part of the day's free model quota.</p>
{% if message %}<p class="warn">{{ message }}</p>{% endif %}
<form method="post" action="{{ url_for('refresh') }}">
<label>Password <input type="password" name="password" autofocus></label>
<button type="submit">Start scan</button></form></section>{% endblock %}"""


@app.route("/refresh", methods=["GET", "POST"])
def refresh():
    key = request.args.get("key", "")
    if key and _lock_on():
        ok, msg = _check_password(key)
        if not ok:
            return msg, 403
        return ("scan started" if _start_scan() else "scan already running"), 202
    if request.method == "POST" and _lock_on():
        ok, msg = _check_password(request.form.get("password", ""))
        if not ok:
            return render_template_string(LOCK_FORM, message=msg, tab=""), 403
        session["scan_ok"] = True
    if not _unlocked():
        return render_template_string(LOCK_FORM, message="", tab="")
    _start_scan()
    return redirect(url_for("scan"))


SCAN_PAGE = """{% extends "base.html" %}{% block content %}
<section class="panel"><h2>Scan</h2>
{% if p.running %}<meta http-equiv="refresh" content="10">{% endif %}
<p><b>Status:</b> {{ "running" if p.running else "idle" }} &middot; <b>Stage:</b> {{ p.stage }}
{% if p.total %}({{ p.done }} / {{ p.total }}){% endif %}</p>
<p><b>Started:</b> {{ p.started or "-" }} &middot; <b>Finished:</b> {{ p.finished or "-" }}</p>
{% if p.error %}<p class="warn"><b>Died with:</b> {{ p.error }}</p>{% endif %}
{% if p.running %}<p class="muted small">Keep this tab open: it refreshes every 10 seconds, which keeps the free server awake.</p>
{% else %}<p><a class="button" href="{{ url_for('refresh') }}">Run scan now</a></p>{% endif %}
<pre class="log">{% for line in p.log %}{{ line }}
{% endfor %}</pre></section>{% endblock %}"""


@app.route("/scan")
def scan():
    return render_template_string(SCAN_PAGE, p=collectors.PROGRESS, tab="")


# ---------------------------------------------------------------------------
# Diagnostics (Part 11)
# ---------------------------------------------------------------------------
def _plain(title, body):
    return (f"<!doctype html><html><head><meta charset='utf-8'><title>{html.escape(title)}</title>"
            "<meta name='viewport' content='width=device-width, initial-scale=1'>"
            "<style>body{font:15px/1.5 system-ui,sans-serif;margin:24px;max-width:920px;color:#1d2433}"
            "table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #dde;padding:6px 8px;"
            "text-align:left;vertical-align:top}.bad{color:#b42318;font-weight:600}.ok{color:#05603a}"
            "code{background:#f2f4f7;padding:1px 4px;border-radius:3px}</style></head><body>"
            f"<h1>{html.escape(title)}</h1>{body}"
            "<p><a href='/'>Overview</a> &middot; <a href='/debug'>/debug</a> &middot; "
            "<a href='/features'>/features</a> &middot; <a href='/sources'>/sources</a></p></body></html>")


@app.route("/debug")
def debug():
    rows = []
    for name in EXPECTED_FILES:
        where = _find_file(name)
        cell = (f"<span class='ok'>found</span> <code>{html.escape(os.path.relpath(where, BASE))}</code>"
                if where else "<span class='bad'>MISSING</span>")
        rows.append(f"<tr><td>{name}</td><td>{cell}</td></tr>")
    env = {k: bool(os.environ.get(k)) for k in ("GEMINI_API_KEY", "YOUTUBE_API_KEY", "SEC_USER_AGENT", "SCAN_PASSWORD",
                                                "OPENFDA_API_KEY", "NCBI_API_KEY", "AUTO_SCAN", "DATA_FILE")}
    env_rows = "".join(f"<tr><td>{k}</td><td>{'<span class=ok>set</span>' if v else 'not set'}</td></tr>"
                       for k, v in env.items())
    df = collectors.DATA_FILE
    exists = os.path.exists(df)
    ai = brain.status()
    body = ("<h2>Files</h2><table>" + "".join(rows) + "</table>"
            "<h2>Environment (values are never shown)</h2><table>" + env_rows + "</table>"
            f"<h2>State</h2><table><tr><td>Scan lock</td><td>{'on' if _lock_on() else 'off (SCAN_PASSWORD not set)'}</td></tr>"
            f"<tr><td>Data file</td><td><code>{html.escape(df)}</code>: "
            f"{('exists, ' + str(os.path.getsize(df) // 1024) + ' KB') if exists else 'not yet written'}</td></tr>"
            f"<tr><td>Scan</td><td>{html.escape(str(collectors.PROGRESS['stage']))} (running: {collectors.PROGRESS['running']})</td></tr>"
            f"<tr><td>AI model</td><td>{html.escape(str(ai['model'] or 'not discovered yet'))}</td></tr>"
            f"<tr><td>AI last error</td><td>{html.escape(ai['last_error'] or '-')}</td></tr>"
            f"<tr><td>Python</td><td>{html.escape(sys.version.split()[0])}</td></tr></table>")
    return _plain("Debug", body)


@app.route("/features")
def features():
    modules = {"app.py": BUILD, "config.py": config.BUILD, "lens.py": lens.BUILD,
               "portfolio.py": portfolio.BUILD, "trials.py": trials.BUILD, "registries.py": registries.BUILD,
               "collectors.py": collectors.BUILD, "streams.py": streams.BUILD, "brain.py": brain.BUILD}
    for f in ["test_lens.py"] + TEMPLATES + ["style.css"]:
        modules[f] = _stamp_of(f) or "MISSING"
    verdict = ("<p class='ok'><b>All build stamps match.</b> What you uploaded is what is running.</p>"
               if len(set(modules.values())) == 1 else
               "<p class='bad'><b>BUILD STAMPS DO NOT MATCH.</b> Some files are from a different release. "
               "Re-upload every file before debugging anything else.</p>")
    rows = "".join(f"<tr><td>{k}</td><td class='{'ok' if v == BUILD else 'bad'}'>{html.escape(str(v))}</td></tr>"
                   for k, v in modules.items())
    feats = ("<h2>This build</h2><ul>"
             "<li>Biopharma services edition: therapy areas, molecules, target accounts (CRO and CDMO fit), "
             "biosimilars, CDMO &amp; CRO market, practitioner voice</li>"
             "<li>GLP-1 tracker sources added: openFDA (Drugs@FDA, NDC, FAERS, recalls), SEC EDGAR, PubMed, "
             "Health Canada DPD, Wikimedia pageviews, World Bank / WHO, YouTube comments, deal terms from news; "
             "new tabs Catalysts, Approvals &amp; quality, Markets</li>"
             f"<li>Pipeline: live ClinicalTrials.gov, {sum(len(r['countries']) for r in config.REGIONS)} APMEA countries, "
             f"{len(config.THERAPY_AREAS)} therapy areas</li>"
             f"<li>{sum(1 for c in config.COMPETITORS if c.get('star'))} rival searches; "
             f"{len(config.PUBLICATIONS)} site-scoped publications; {len(config.DIRECT_FEEDS)} direct feeds (unverified)</li>"
             "<li>Weekly scan; scan lock with cron key; checkpoint saves</li></ul>")
    return _plain("Features", verdict + "<table>" + rows + "</table>" + feats)


@app.route("/test-ai")
def test_ai():
    res = brain.test_call()
    ok = bool(res.get("reply"))
    body = (f"<p class='{'ok' if ok else 'bad'}'><b>{'Model call succeeded' if ok else 'Model call failed'}</b></p><table>"
            f"<tr><td>Key set</td><td>{brain.status()['key_set']}</td></tr>"
            f"<tr><td>Model</td><td>{html.escape(str(res.get('model')))}</td></tr>"
            f"<tr><td>Settings accepted</td><td>{html.escape(str(res.get('profile')))}</td></tr>"
            f"<tr><td>Reply</td><td><code>{html.escape(str(res.get('reply')))}</code></td></tr>"
            f"<tr><td>Exact error</td><td>{html.escape(res.get('error') or '-')}</td></tr>"
            f"<tr><td>Took</td><td>{res.get('seconds')} s</td></tr></table>")
    return _plain("Test AI", body)


FIND_PAGE = """{% extends "base.html" %}{% block content %}
<section class="panel"><h2>Find</h2>
<form method="get"><input name="q" value="{{ q }}" placeholder="headline words, NCT ID, molecule or sponsor" size="50">
<button type="submit">Find</button></form>
{% if q %}
<p>Trials: {{ trials|length }} &middot; news kept: {{ kept|length }} &middot; rejected: {{ rejected|length }}
&middot; competitor: {{ rivals|length }}</p>
<p class="muted small">Nothing anywhere means a collection problem. Rejected means a scoring problem.</p>
{% if trials %}<h3>Trials</h3><table class="tbl"><tr><th>Trial</th><th>Sponsor</th><th>Area</th><th>Molecule</th><th>Kind</th><th>Regions</th></tr>
{% for t in trials[:50] %}<tr><td><a href="https://clinicaltrials.gov/study/{{ t.nct }}" target="_blank" rel="noopener">{{ t.nct }}</a> {{ t.title }}</td>
<td>{{ t.account_alias or t.sponsor }}</td><td>{{ TA_LABEL[t.ta] }}</td><td>{{ t.lead }} ({{ MOD_LABEL[t.modality] }})</td><td>{{ t.kind }}</td>
<td>{{ t.regions|labels(REGION_LABEL)|join(', ') }}</td></tr>{% endfor %}</table>{% endif %}
{% for group, rows in [("Kept", kept), ("Competitor", rivals), ("Rejected", rejected)] %}{% if rows %}
<h3>{{ group }}</h3><table class="tbl"><tr><th>Headline</th><th>Source</th><th>Score</th><th>Why</th></tr>
{% for r in rows[:50] %}<tr><td><a href="{{ r.url }}" target="_blank" rel="noopener">{{ r.title }}</a></td><td>{{ r.source }}</td>
<td>{{ r.score }}</td><td class="tags">{% for w in (r.why or []) %}<span class="tag">{{ w }}</span>{% endfor %}</td></tr>{% endfor %}
</table>{% endif %}{% endfor %}{% endif %}</section>{% endblock %}"""


@app.route("/find")
def find():
    q = (request.args.get("q") or "").strip()
    data = collectors.load()
    ql = q.lower()
    match = lambda rows: [r for r in rows if ql in (r.get("title", "") + " " + r.get("url", "")).lower()]
    tmatch = [t for t in data.get("trials", []) if ql in " ".join(
        str(t.get(k) or "") for k in ("nct", "title", "sponsor", "lead")).lower()] if q else []
    return render_template_string(FIND_PAGE, q=q, tab="", trials=tmatch,
                                  kept=match(data.get("news", [])) if q else [],
                                  rivals=match(data.get("rivals", [])) if q else [],
                                  rejected=match(data.get("rejected", [])) if q else [])


@app.route("/api/data")
def api_data():
    return jsonify(collectors.load())


@app.route("/healthz")
def healthz():
    return "ok", 200


@app.route("/static/<path:fname>")
def static_file(fname):
    if os.path.splitext(fname)[1].lower() not in SERVABLE or ".." in fname:
        abort(404)
    for folder in (BASE, os.path.join(BASE, "static")):
        if os.path.isfile(os.path.join(folder, fname)):
            return send_from_directory(folder, fname)
    abort(404)


@app.errorhandler(Exception)
def _on_error(exc):
    if isinstance(exc, HTTPException):
        if exc.code == 404:
            return _plain("Not found", "<p>No page at this address.</p>"), 404
        return exc
    found = "".join(
        f"<tr><td>{n}</td><td>{html.escape(os.path.relpath(p, BASE)) if (p := _find_file(n)) else '<span class=bad>MISSING</span>'}</td></tr>"
        for n in EXPECTED_FILES)
    body = (f"<p class='bad'><b>{html.escape(type(exc).__name__)}:</b> {html.escape(str(exc)[:500])}</p>"
            f"<p>Page: <code>{html.escape(request.path)}</code></p>"
            "<h2>What the server can see</h2><table>" + found + "</table>"
            "<p>Upload any missing file to the top level of the repository.</p>")
    return _plain("Something broke", body), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
