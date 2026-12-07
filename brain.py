"""
brain.py: every call to Google Gemini. Nothing else may call the model.

Rules from the brief:
  6  thinking tokens eat the output budget, so switch thinking off where allowed
  7  negotiate settings with an ordered list of profiles; any HTTP 400 moves on
  8  probe models with a real call; never trust ListModels; never cache a
     discovery failure permanently; always record LAST_ERROR
  14 screen practitioner posts in one global pass, defaulting to keep, with a floor
  21 prompts describe the business generically
The key travels in a header, never in a URL, so it cannot leak into logs.
"""

import json
import os
import re
import threading
import time
import urllib.error
import urllib.request

import config

BUILD = "2026-12-07.b8"

BASE = "https://generativelanguage.googleapis.com/v1beta"

PROFILES = [
    {"thinking_off": True,  "json_mime": True,  "headroom": 1},
    {"thinking_off": False, "json_mime": True,  "headroom": 4},
    {"thinking_off": True,  "json_mime": False, "headroom": 1},
    {"thinking_off": False, "json_mime": False, "headroom": 4},
]
FALLBACK_MODELS = ["gemini-2.5-flash-lite", "gemini-2.5-flash", "gemini-2.0-flash",
                   "gemini-flash-lite-latest", "gemini-flash-latest"]
DISCOVERY_RETRY_SECONDS = 120

LAST_ERROR = ""
MODEL = None
PROFILE = None
TALLY = {"calls": 0, "ok": 0, "failed": 0, "probes": 0}
_last_call = [0.0]
_last_discovery_fail = [0.0]
_lock = threading.Lock()


def _key():
    return os.environ.get("GEMINI_API_KEY", "").strip()


def _scrub(text):
    k = _key()
    text = str(text or "")
    return text.replace(k, "[key]") if k else text


def _set_error(msg):
    global LAST_ERROR
    LAST_ERROR = _scrub(msg)[:400]


def _http(url, payload=None, timeout=90):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if data else "GET",
                                 headers={"Content-Type": "application/json",
                                          "x-goog-api-key": _key()})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _err_body(exc):
    try:
        body = exc.read().decode("utf-8", "replace")
        msg = json.loads(body).get("error", {}).get("message", body)
    except Exception:
        msg = ""
    return _scrub(f"HTTP {exc.code}: {msg}")[:300]


def _config(profile, max_tokens):
    cfg = {"temperature": 0.3, "maxOutputTokens": int(max_tokens)}
    if profile["json_mime"]:
        cfg["responseMimeType"] = "application/json"
    if profile["thinking_off"]:
        cfg["thinkingConfig"] = {"thinkingBudget": 0}
    return cfg


def _text_of(out):
    parts = (out.get("candidates") or [{}])[0].get("content", {}).get("parts", [])
    return "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()


# ---------------------------------------------------------------------------
# Discovery
# ---------------------------------------------------------------------------
def _rank(names):
    """Newest and cheapest first: higher version, then lite > flash > others."""
    def version(n):
        m = re.search(r"gemini-(\d+(?:\.\d+)?)", n)
        return float(m.group(1)) if m else 0.0

    def tier(n):
        if "flash-lite" in n:
            return 0
        if "flash" in n:
            return 1
        return 2

    usable = [n for n in names if "gemini" in n and not any(
        bad in n for bad in ("embedding", "tts", "image", "audio", "live", "vision",
                             "thinking", "exp", "preview-tts", "robotics", "computer-use",
                             "pro"))]
    return sorted(set(usable), key=lambda n: (-version(n), tier(n), len(n)))


def _list_models():
    try:
        out = _http(f"{BASE}/models?pageSize=200", timeout=30)
        names = [m["name"].split("/", 1)[-1] for m in out.get("models", [])
                 if "generateContent" in m.get("supportedGenerationMethods", [])]
        return _rank(names)
    except Exception as exc:
        _set_error(f"ListModels failed: {type(exc).__name__}")
        return []


def _probe(name):
    """Call the model for real. Returns the first profile it accepts, or None."""
    for profile in PROFILES:
        payload = {"contents": [{"role": "user", "parts": [{"text":
                       'Reply with only this JSON: {"ok":true}'}]}],
                   "generationConfig": _config(profile, 1200 * profile["headroom"])}
        TALLY["probes"] += 1
        try:
            out = _http(f"{BASE}/models/{name}:generateContent", payload, timeout=60)
            if _text_of(out):
                return profile
            _set_error(f"{name}: empty reply with profile {profile}")
        except urllib.error.HTTPError as exc:
            _set_error(f"probe {name}: {_err_body(exc)}")
            if exc.code == 400:
                continue          # settings rejected: try a simpler profile
            if exc.code in (403, 404):
                return None       # model not usable at all
            continue
        except Exception as exc:
            _set_error(f"probe {name}: {type(exc).__name__}: {exc}")
            continue
    return None


def discover(force=False):
    """Find a working model. Success is cached; failure is retried later."""
    global MODEL, PROFILE
    if not _key():
        _set_error("GEMINI_API_KEY is not set")
        return None
    if MODEL and not force:
        return MODEL
    if (not force and _last_discovery_fail[0]
            and time.time() - _last_discovery_fail[0] < DISCOVERY_RETRY_SECONDS):
        return None
    candidates = _list_models()
    for fb in FALLBACK_MODELS:
        if fb not in candidates:
            candidates.append(fb)
    for name in candidates[:6]:
        profile = _probe(name)
        if profile:
            MODEL, PROFILE = name, profile
            _last_discovery_fail[0] = 0.0
            return MODEL
        time.sleep(1)
    _last_discovery_fail[0] = time.time()
    if not LAST_ERROR:
        _set_error("no model answered a probe")
    return None


# ---------------------------------------------------------------------------
# Calling
# ---------------------------------------------------------------------------
def _parse_json(text):
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except Exception:
        pass
    for open_c, close_c in (("{", "}"), ("[", "]")):
        a, b = text.find(open_c), text.rfind(close_c)
        if a != -1 and b > a:
            try:
                return json.loads(text[a:b + 1])
            except Exception:
                continue
    return None


def call(prompt, max_tokens=1500):
    """Send one prompt; return parsed JSON (dict or list) or None."""
    global PROFILE
    with _lock:
        if not discover():
            TALLY["failed"] += 1
            return None
        start = PROFILES.index(PROFILE) if PROFILE in PROFILES else 0
        for profile in PROFILES[start:]:
            for attempt in range(2):
                gap = config.MIN_GAP_SECONDS - (time.time() - _last_call[0])
                if gap > 0:
                    time.sleep(gap)
                _last_call[0] = time.time()
                TALLY["calls"] += 1
                payload = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                           "generationConfig": _config(profile, max_tokens * profile["headroom"])}
                try:
                    out = _http(f"{BASE}/models/{MODEL}:generateContent", payload)
                    text = _text_of(out)
                    if not text:
                        reason = (out.get("candidates") or [{}])[0].get("finishReason", "?")
                        _set_error(f"{MODEL}: empty reply (finishReason={reason})")
                        break                      # try the next profile
                    data = _parse_json(text)
                    if data is None:
                        _set_error(f"{MODEL}: reply was not JSON")
                        break
                    PROFILE = profile
                    TALLY["ok"] += 1
                    return data
                except urllib.error.HTTPError as exc:
                    _set_error(_err_body(exc))
                    if exc.code == 400:
                        break                      # next profile, whatever the text says
                    if exc.code == 429 and attempt == 0:
                        time.sleep(30)
                        continue
                    if exc.code >= 500 and attempt == 0:
                        time.sleep(5)
                        continue
                    TALLY["failed"] += 1
                    return None
                except Exception as exc:
                    _set_error(f"{type(exc).__name__}: {exc}")
                    if attempt == 0:
                        continue
                    TALLY["failed"] += 1
                    return None
        TALLY["failed"] += 1
        return None


def status():
    return {"key_set": bool(_key()), "model": MODEL, "profile": PROFILE,
            "last_error": LAST_ERROR, "tally": dict(TALLY)}


def test_call():
    """One real call for /test-ai."""
    t0 = time.time()
    model = discover(force=True)
    out = {"model": model, "profile": PROFILE, "reply": None, "error": LAST_ERROR,
           "seconds": 0.0}
    if model:
        reply = call('Reply with only this JSON: {"ok": true, "note": "short greeting"}', 200)
        out["reply"] = reply
        out["error"] = "" if reply else LAST_ERROR
    out["seconds"] = round(time.time() - t0, 1)
    return out




# ---------------------------------------------------------------------------
# The jobs (Part 7). Prompts describe the business generically (rule 21).
# The data sent is public: registry records and published news.
# ---------------------------------------------------------------------------
def _lines(stories, limit):
    rows = []
    for i, s in enumerate(stories[:limit]):
        bits = [f"[{i}] {s.get('title', '')}", f"({s.get('source', '')}, {(s.get('published') or '')[:10]})"]
        if s.get("summary"):
            bits.append("- " + s["summary"][:200])
        rows.append(" ".join(bits))
    return "\n".join(rows)


def learn_vocab(headlines, known_terms):
    """Extract company, product and programme names nobody configured."""
    if not headlines:
        return [], {}
    known = ", ".join(sorted(known_terms)[:300])
    prompt = (
        f"You help maintain a keyword list for a news filter used by {config.BUSINESS_DESCRIPTION}.\n"
        "From the trade-press headlines below, list up to 40 NEW names of biopharma companies, "
        "CDMOs, CROs, drug candidates or platforms that are NOT already in the known list. "
        "Lowercase them. Skip generic words.\n"
        "Also list any of your new terms that are ordinary words or place names, each with 2-4 "
        "short lowercase phrases that would show the text is NOT about the company.\n"
        'Return JSON only: {"terms": ["..."], "ambiguous": {"term": ["blocker", "..."]}}\n\n'
        f"Known list (partial): {known}\n\nHeadlines:\n" + "\n".join(headlines))
    data = call(prompt, 1500)
    if not isinstance(data, dict):
        return [], {}
    terms, known_set = [], {k.lower() for k in known_terms}
    for t in data.get("terms", []) or []:
        t = str(t).strip().lower()
        if 3 <= len(t) <= 40 and t not in known_set and t not in terms:
            terms.append(t)
    amb = {}
    for k, v in (data.get("ambiguous") or {}).items():
        k = str(k).strip().lower()
        if k in terms and isinstance(v, list):
            amb[k] = [str(b).lower() for b in v][:5]
    return terms[:40], amb


def screen_voice(posts):
    """One global pass over every post (rule 14). Default to keeping."""
    if not posts:
        return [], 0
    kept = []
    for start in range(0, len(posts), config.SCREEN_BATCH):
        batch = posts[start:start + config.SCREEN_BATCH]
        listing = "\n".join(f"[{i}] {p.get('source', '')}: {p.get('title', '')} - {p.get('summary', '')[:200]}"
                            for i, p in enumerate(batch))
        prompt = (
            "Below are public posts by people who work in clinical research, biotech and pharma "
            "manufacturing. Keep any post that is plausibly about clinical trials, CROs, CDMOs, "
            "sponsors, sites, vendors, outsourcing, tech transfer, manufacturing, biosimilars, or "
            "working conditions in these jobs. DEFAULT TO KEEPING. Drop a post only if it is clearly "
            "about something else.\n"
            'Return JSON only: {"drop": [indices to drop]}\n\n' + listing)
        data = call(prompt, 600)
        drop = {i for i in (data or {}).get("drop", []) or [] if isinstance(i, int)} if isinstance(data, dict) else set()
        kept += [p for i, p in enumerate(batch) if i not in drop]
    if len(kept) < len(posts) * config.VOICE_SCREEN_FLOOR:
        seen = {p.get("url") for p in kept}
        kept += [p for p in posts if p.get("url") not in seen]
    return kept, len(posts) - len(kept)


def _brief_shape():
    return ('{"read": "2-4 sentences", "implications": ["2-3 short bullets for a CDMO/CRO '
            'provider"], "watch": "the one thing to watch next"}')


def _clean_brief(data, extra=()):
    if not isinstance(data, dict) or not data.get("read"):
        return None
    out = {"read": str(data.get("read", ""))[:1400],
           "implications": [str(x)[:300] for x in (data.get("implications") or [])][:4],
           "watch": str(data.get("watch", ""))[:300], "model": MODEL}
    for k in extra:
        if k in data:
            out[k] = data[k]
    return out


def write_exec_brief(kpis, tas, accounts, news, signals=""):
    ta_lines = "\n".join(f"- {v['label']}: {v['trials']} trials, {v['molecules']} molecules, "
                         f"{v['sponsors']} sponsors, {v['new']} new this quarter, {v['biosimilar']} biosimilar"
                         for v in tas.values() if v["trials"])
    acct_lines = "\n".join(f"- #{a['rank']} {a['name']} ({a['kind']}; {a['trials']} trials; CRO fit "
                           f"{a['cro_score']}, CDMO fit {a['cdmo_score']}; top areas "
                           f"{', '.join(list(a['tas'])[:2])})" for a in accounts[:12])
    prompt = (
        f"You are the strategy analyst for {config.BUSINESS_DESCRIPTION}. Write the weekly executive "
        "summary for its leadership, using ONLY the data below (live registry counts of active "
        "industry-sponsored trials with APMEA sites, a ranked account list, and recent news). Be "
        "concrete and name therapy areas and companies. Do not invent numbers.\n"
        'Return JSON only: {"headline": "one sentence, max 20 words, the single most important '
        'takeaway for a CEO", "read": "3-4 sentences", "priorities": ["3-4 priorities, each starting '
        'with a verb, max 22 words, naming the account or area"], "watch": "the one thing to watch next"}\n\n'
        f"Totals: {kpis}\n\nTherapy areas:\n{ta_lines}\n\nTop-ranked accounts:\n{acct_lines}\n\n"
        f"Recent news:\n{_lines(news, 25)}\n\nRegistry signals:\n{signals or '- none'}")
    out = _clean_brief(call(prompt, 1500), ("priorities", "headline"))
    if out is not None:
        out["priorities"] = [str(p)[:300] for p in (out.get("priorities") or [])][:4]
        out["headline"] = str(out.get("headline") or "")[:200]
    return out


def write_ta_brief(label, summary, molecules, news):
    mol_lines = "\n".join(f"- {m['name']} ({m['modality']}, {m['phase_label']}, "
                          f"{', '.join(n for n, _ in m['sponsors'][:2])}, {m['kind']})"
                          for m in molecules[:30])
    prompt = (
        f"You are a portfolio analyst for {config.BUSINESS_DESCRIPTION}.\n"
        f"Therapy area: {label}. Using ONLY the live registry data and news below, say what is "
        "happening in this area across APMEA: which modalities and sponsors are driving it, where "
        "trials are concentrated, how much is late-stage, and what that means for clinical-research "
        "and development/manufacturing demand. Name molecules and companies. Do not invent facts.\n"
        f"Return JSON only: {_brief_shape()}\n\n"
        f"Summary: trials {summary['trials']}, molecules {summary['molecules']}, sponsors "
        f"{summary['sponsors']}, new this quarter {summary['new']}, biosimilar {summary['biosimilar']}, "
        f"phase mix {summary['phase_mix']}, modality mix {summary['modality_mix']}, regions "
        f"{summary['regions']}, top sponsors {[s[0] for s in summary['top_sponsors'][:8]]}\n\n"
        f"Most advanced molecules:\n{mol_lines}\n\nRelated news:\n{_lines(news, 12)}")
    return _clean_brief(call(prompt, 1300))


def write_account_angles(accounts):
    """One call: a short targeting angle for each top account."""
    if not accounts:
        return {}
    rows = []
    for i, a in enumerate(accounts):
        mols = ", ".join(f"{m['name']} ({m['modality']}, P{m['phase']:g})" for m in a["top_molecules"][:5])
        rows.append(f"[{i}] {a['name']} | {a['kind']} | {a['trials']} active trials | countries "
                    f"{', '.join(a['countries'][:6])} | areas {', '.join(list(a['tas'])[:3])} | "
                    f"multi-regional share {a['mrct_share']:.0%} | rival CROs named as collaborators: "
                    f"{', '.join(p for p, _ in a.get('rival_partners', [])) or 'none'} | existing collaborator of ours: "
                    f"{'yes' if a.get('existing_relationship') else 'no'} | PPD play: {a.get('ppd_play', '')} "
                    f"(score {a['cro_score']}) | Patheon play: {a.get('patheon_play', '')} (score {a['cdmo_score']}) | "
                    f"Chinese CDMO exposure (BIOSECURE): {', '.join(a.get('biosecure_via', [])) or 'none seen'} | "
                    f"phase 2 readouts due 12 mo: {a.get('p2_readouts', 0)}, phase 3 readouts due 18 mo: {a.get('p3_readouts', 0)} | "
                    f"lead molecules: {mols}")
    prompt = (
        f"You advise the leadership of {config.BUSINESS_DESCRIPTION} on which biopharma accounts to "
        "prioritise. For each account below, write ONE sentence (max 30 words) on the most "
        "promising angle: clinical research (CRO), development & manufacturing (CDMO), or both, "
        "and why, based ONLY on the data given; use the plays as a guide. Do not invent facts.\n"
        'Return JSON only: {"angles": [{"i": 0, "service": "CRO|CDMO|Both", "angle": "..."}]}\n\n'
        + "\n".join(rows))
    data = call(prompt, 2000)
    out = {}
    if isinstance(data, dict):
        for row in data.get("angles", []) or []:
            if isinstance(row, dict) and isinstance(row.get("i"), int) and 0 <= row["i"] < len(accounts):
                out[accounts[row["i"]]["slug"]] = {
                    "service": str(row.get("service", ""))[:8],
                    "angle": str(row.get("angle", ""))[:260]}
    return out


def write_biosimilar_brief(rows):
    lines = "\n".join(f"- {b['reference']}: {b['developers']} developers, {b['trials']} trials, "
                      f"max phase {b['max_phase']:g}, developers: "
                      f"{', '.join(d['name'] for d in b['devs'][:6])}" for b in rows[:25])
    prompt = (
        f"You are a biosimilars analyst for {config.BUSINESS_DESCRIPTION}. Using ONLY the live registry "
        "data below (active biosimilar trials with APMEA sites), say which reference biologics are "
        "most crowded, which developers lead, and what that means for clinical and manufacturing "
        "demand in the region. Do not invent facts.\n"
        f"Return JSON only: {_brief_shape()}\n\n{lines}")
    return _clean_brief(call(prompt, 1200))


def write_market_brief(news, rivals):
    rival_lines = "\n".join(f"- {r.get('rival', '')}: {r.get('title', '')}" for r in rivals[:25])
    prompt = (
        f"You are a market analyst for {config.BUSINESS_DESCRIPTION}. Using ONLY the stories below, "
        "summarise what is moving in the APMEA CDMO and CRO market: competitor moves, capacity, "
        "deals, policy (e.g. BIOSECURE, localisation). Name companies. Do not invent facts.\n"
        f"Return JSON only: {_brief_shape()}\n\nCompetitor stories:\n{rival_lines or '- none'}\n\n"
        f"Industry stories:\n{_lines(news, 30)}")
    return _clean_brief(call(prompt, 1300))


def write_voice_brief(posts, comments=()):
    """Comments arrive in memory only and are never stored (as in the GLP-1 tracker)."""
    listing = "\n".join(f"- {p.get('source', '')}: {p.get('title', '')} - {p.get('summary', '')[:160]}"
                        for p in posts[:50])
    if comments:
        listing += "\n\nViewer comments under industry videos:\n" + "\n".join(
            f"- on '{c['video'][:60]}': {c['text'][:200]}" for c in list(comments)[:60])
    prompt = (
        "Summarise what people working in clinical research, biotech and pharma manufacturing are "
        f"saying about CROs, CDMOs and sponsors, for {config.BUSINESS_DESCRIPTION}. Using ONLY the "
        "posts below, give the recurring pain points and praise (service, turnover, budgets, "
        "timelines, quality, communication). Do not invent anything.\n"
        'Return JSON only: {"read": "2-3 sentences", "themes": ["short theme", "..."]}\n\n' + listing)
    data = call(prompt, 800)
    if not isinstance(data, dict) or not data.get("read"):
        return None
    return {"read": str(data["read"])[:800],
            "themes": [str(t)[:120] for t in (data.get("themes") or [])][:6]}
