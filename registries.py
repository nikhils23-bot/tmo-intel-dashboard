"""
registries.py: the GLP-1 tracker's registry and reference sources, turned to
the CDMO / CRO question. One function per source; each returns
(data, status) where status = {"name", "state": live|down|off, "detail", "used_for"}.

  openfda_approvals()    Drugs@FDA original approvals (NDA, BLA, ANDA)
  openfda_recalls()      FDA drug recalls (enforcement reports) by APMEA firms
  openfda_footprint()    NDC directory listings + FAERS report volume per account
  pubmed_velocity()      PubMed papers in the last 12 months per molecule
  edgar_dependence()     SEC EDGAR filers naming APMEA CDMOs / CROs
  canada_biosimilars()   Health Canada DPD registrations per reference biologic
  wiki_attention()       Wikimedia pageviews for Thermo Fisher brands and rivals
  country_context()      World Bank population, health spend, UHC index (WHO first)

No secret is ever placed in a stored URL or error message.
"""

import datetime as dt
import json
import os
import re
import time
import urllib.parse

import config
import lens
import streams

BUILD = "2026-12-06.b4"

OPENFDA = "https://api.fda.gov/drug"


def _status(name, used_for, state="live", detail=""):
    return {"name": name, "used_for": used_for, "state": state, "detail": detail}


def _json(url, headers=None, timeout=None):
    """(status, data, error). Never raises."""
    h = {"User-Agent": "tmo-intel-dashboard/3.0", "Accept": "application/json"}
    h.update(headers or {})
    status, body, err = streams.http_get(url, headers=h, timeout=timeout)
    if status != 200:
        return status, None, err or f"HTTP {status}"
    try:
        return 200, json.loads(body), ""
    except Exception as exc:
        return 0, None, "bad JSON: " + type(exc).__name__


def _ymd(d):
    return d.strftime("%Y%m%d")


def _fda_url(endpoint, search, limit=1000, skip=0):
    q = urllib.parse.quote(search.replace(" ", "+"), safe=':[]+"()*')
    url = f"{OPENFDA}/{endpoint}.json?search={q}&limit={limit}"
    if skip:
        url += f"&skip={skip}"
    key = os.environ.get("OPENFDA_API_KEY", "").strip()
    if key:
        url += "&api_key=" + urllib.parse.quote(key)
    return url


def _fda_pages(endpoint, search):
    """All results across pages. openFDA answers 404 when nothing matches."""
    rows, err = [], ""
    for page in range(config.OPENFDA_MAX_PAGES):
        status, data, e = _json(_fda_url(endpoint, search, 1000, page * 1000))
        if status == 404:
            break
        if status != 200:
            err = e
            break
        res = data.get("results", []) or []
        rows += res
        total = (data.get("meta", {}).get("results", {}) or {}).get("total", 0)
        if len(rows) >= total or not res:
            break
        time.sleep(0.3)
    return rows, err


def _fda_total(endpoint, search):
    status, data, err = _json(_fda_url(endpoint, search, 1))
    if status == 404:
        return 0, ""
    if status != 200:
        return None, err
    return (data.get("meta", {}).get("results", {}) or {}).get("total", 0), ""


# ---------------------------------------------------------------------------
# openFDA
# ---------------------------------------------------------------------------
def openfda_approvals(today):
    start = today - dt.timedelta(days=config.APPROVAL_WINDOW_DAYS)
    search = (f"submissions.submission_status_date:[{_ymd(start)}+TO+{_ymd(today)}]"
              "+AND+submissions.submission_type:ORIG")
    raw, err = _fda_pages("drugsfda", search)
    rows = []
    for r in raw:
        app = r.get("application_number", "")
        kind = re.match(r"[A-Z]+", app)
        kind = kind.group(0) if kind else ""
        for s in r.get("submissions", []) or []:
            d = s.get("submission_status_date", "")
            if s.get("submission_type") == "ORIG" and s.get("submission_status") == "AP" \
                    and _ymd(start) <= d <= _ymd(today):
                prods = r.get("products", []) or [{}]
                ingr = sorted({i.get("name", "") for p in prods for i in (p.get("active_ingredients") or [])})
                rows.append({"date": f"{d[:4]}-{d[4:6]}-{d[6:8]}", "sponsor": r.get("sponsor_name", ""),
                             "brand": (prods[0].get("brand_name") or "").title(),
                             "ingredient": ", ".join(ingr)[:120].lower(), "app": app, "type": kind,
                             "form": (prods[0].get("dosage_form") or "").lower(),
                             "url": f"https://www.accessdata.fda.gov/scripts/cder/daf/index.cfm?event=overview.process&ApplNo={app[len(kind):]}"})
                break
    rows.sort(key=lambda x: x["date"], reverse=True)
    st = _status("openFDA Drugs@FDA (approvals)", "Approvals & quality; account pages",
                 "live" if rows or not err else "down",
                 f"{len(rows)} original approvals in {config.APPROVAL_WINDOW_DAYS // 30} months" if not err else err)
    return rows, st


def _apmea_country(c):
    name = lens.country_name(c or "")
    if lens.regions_of_countries([name]):
        return name
    low = (c or "").lower()
    for r in config.REGIONS:
        for country in r["countries"]:
            if country.lower().split(",")[0] in low:
                return country
    return None


def openfda_recalls(today):
    start = today - dt.timedelta(days=config.RECALL_WINDOW_DAYS)
    raw, err = _fda_pages("enforcement", f"report_date:[{_ymd(start)}+TO+{_ymd(today)}]")
    rows = []
    for r in raw:
        country = _apmea_country(r.get("country"))
        if not country:
            continue
        d = r.get("report_date", "")
        rows.append({"date": f"{d[:4]}-{d[4:6]}-{d[6:8]}", "firm": r.get("recalling_firm", ""),
                     "country": country, "region": (lens.regions_of_countries([country]) or [""])[0],
                     "classification": r.get("classification", ""), "status": r.get("status", ""),
                     "product": (r.get("product_description") or "")[:220],
                     "reason": (r.get("reason_for_recall") or "")[:260],
                     "recall_number": r.get("recall_number", "")})
    rows.sort(key=lambda x: x["date"], reverse=True)
    st = _status("FDA recalls (openFDA enforcement)", "Approvals & quality; account pages",
                 "live" if not err else "down",
                 f"{len(raw)} US drug recalls in 12 months, {len(rows)} by APMEA firms" if not err else err)
    return rows, st


def _search_name(account):
    return account["key"].split(" (")[0]


def openfda_footprint(accounts, today):
    """NDC listings and FAERS report volume per top account (US commercial footprint)."""
    start = today - dt.timedelta(days=config.FAERS_WINDOW_DAYS)
    out, ok_ndc, ok_faers, errs = {}, 0, 0, []
    for a in accounts[:config.TOP_ACCOUNTS_FOR_REGISTRIES]:
        name = _search_name(a)
        ndc, e1 = _fda_total("ndc", f'labeler_name:"{name}"')
        time.sleep(0.25)
        faers, e2 = _fda_total("event", f'patient.drug.openfda.manufacturer_name:"{name}"'
                                        f"+AND+receivedate:[{_ymd(start)}+TO+{_ymd(today)}]")
        time.sleep(0.25)
        ok_ndc += ndc is not None
        ok_faers += faers is not None
        errs += [e for e in (e1, e2) if e]
        out[a["slug"]] = {"ndc": ndc, "faers": faers, "searched_as": name}
    n = min(len(accounts), config.TOP_ACCOUNTS_FOR_REGISTRIES)
    st_ndc = _status("openFDA NDC directory", "Account pages (US marketed listings)",
                     "live" if ok_ndc else ("off" if not n else "down"),
                     f"{ok_ndc} of {n} accounts looked up" + (f"; {errs[0]}" if errs and not ok_ndc else ""))
    st_faers = _status("openFDA FAERS", "Account pages (US adverse-event report volume, a use proxy)",
                       "live" if ok_faers else ("off" if not n else "down"),
                       f"{ok_faers} of {n} accounts looked up")
    return out, [st_ndc, st_faers]


# ---------------------------------------------------------------------------
# PubMed
# ---------------------------------------------------------------------------
def pubmed_velocity(molecules):
    """Papers in the last 12 months mentioning each molecule (title/abstract)."""
    key = os.environ.get("NCBI_API_KEY", "").strip()
    out, ok, err = {}, 0, ""
    for m in molecules[:config.PUBMED_MOLECULES]:
        term = f'"{m["name"]}"[tiab]'
        url = ("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pubmed&retmode=json"
               f"&rettype=count&datetype=pdat&reldate=365&term={urllib.parse.quote(term)}")
        if key:
            url += "&api_key=" + urllib.parse.quote(key)
        status, data, e = _json(url)
        time.sleep(config.PUBMED_SPACING if not key else 0.12)
        if status == 200:
            try:
                out[m["key"]] = int(data["esearchresult"]["count"])
                ok += 1
            except (KeyError, ValueError, TypeError):
                err = "unexpected reply"
        else:
            err = e
    st = _status("PubMed (NCBI E-utilities)", "Molecules (research velocity)",
                 "live" if ok else ("off" if not molecules else "down"),
                 f"{ok} molecules counted" + (f"; {err}" if err and not ok else ""))
    return out, st


# ---------------------------------------------------------------------------
# SEC EDGAR full-text search
# ---------------------------------------------------------------------------
def _edgar_name(display):
    return re.sub(r"\s*\(.*$", "", display or "").strip()


def edgar_dependence(today):
    ua = os.environ.get("SEC_USER_AGENT", "").strip()
    if not ua:
        return [], _status("SEC EDGAR full-text search", "CDMO & CRO market (who depends on APMEA providers)",
                           "off", "SEC_USER_AGENT not set in Render (SEC requires a name and email)")
    start = (today - dt.timedelta(days=config.EDGAR_WINDOW_DAYS)).isoformat()
    out, ok, err = [], 0, ""
    for q in config.EDGAR_QUERIES:
        params = {"q": f'"{q}"', "forms": config.EDGAR_FORMS, "startdt": start, "enddt": today.isoformat()}
        url = "https://efts.sec.gov/LATEST/search-index?" + urllib.parse.urlencode(params)
        status, data, e = _json(url, headers={"User-Agent": ua})
        time.sleep(config.EDGAR_SPACING)
        if status != 200 or not isinstance(data, dict):
            err = e
            continue
        ok += 1
        hits = (data.get("hits") or {})
        total = (hits.get("total") or {}).get("value", 0)
        filers = {}
        for h in hits.get("hits", []) or []:
            src = h.get("_source", {}) or {}
            name = _edgar_name((src.get("display_names") or [""])[0])
            if not name:
                continue
            cik = (src.get("ciks") or [""])[0].lstrip("0")
            adsh = src.get("adsh", "")
            fname = (h.get("_id", "").split(":", 1) + [""])[1]
            link = (f"https://www.sec.gov/Archives/edgar/data/{cik}/{adsh.replace('-', '')}/{fname}"
                    if cik and adsh and fname else "")
            f = filers.setdefault(name, {"name": name, "forms": set(), "latest": "", "link": link, "n": 0})
            f["n"] += 1
            f["forms"].add(src.get("form", ""))
            if src.get("file_date", "") > f["latest"]:
                f["latest"], f["link"] = src.get("file_date", ""), link or f["link"]
        rows = sorted(filers.values(), key=lambda f: f["latest"], reverse=True)
        for f in rows:
            f["forms"] = sorted(x for x in f["forms"] if x)
        out.append({"query": q, "total": total, "filers": rows[:30]})
    st = _status("SEC EDGAR full-text search", "CDMO & CRO market (who depends on APMEA providers)",
                 "live" if ok else "down", f"{ok} of {len(config.EDGAR_QUERIES)} queries" + (f"; {err}" if err and not ok else ""))
    return out, st


# ---------------------------------------------------------------------------
# Health Canada Drug Product Database
# ---------------------------------------------------------------------------
HC = "https://health-products.canada.ca/api/drug"


def canada_biosimilars(references):
    out, ok, err, calls = {}, 0, "", 0
    for ref in references[:config.HC_MAX_REFERENCES]:
        url = f"{HC}/activeingredient/?lang=en&type=json&ingredientname={urllib.parse.quote(ref)}"
        status, data, e = _json(url)
        calls += 1
        time.sleep(config.HC_SPACING)
        if status != 200 or not isinstance(data, list):
            err = e or "unexpected reply"
            continue
        ok += 1
        codes = []
        for row in data:
            c = row.get("drug_code")
            if c and c not in codes and ref.split()[0] in (row.get("ingredient_name") or "").lower():
                codes.append(c)
        products = []
        for code in codes[:config.HC_MAX_CODES]:
            s1, prod, _ = _json(f"{HC}/drugproduct/?lang=en&type=json&id={code}")
            s2, stat, _ = _json(f"{HC}/status/?lang=en&type=json&id={code}")
            calls += 2
            time.sleep(config.HC_SPACING)
            p = prod[0] if isinstance(prod, list) and prod else (prod if isinstance(prod, dict) else {})
            s = stat[0] if isinstance(stat, list) and stat else (stat if isinstance(stat, dict) else {})
            if p:
                products.append({"company": (p.get("company_name") or "").title(),
                                 "brand": (p.get("brand_name") or "").title(),
                                 "din": p.get("drug_identification_number", ""),
                                 "status": s.get("status", "")})
        companies = sorted({p["company"] for p in products if p["company"]})
        out[ref] = {"products": products, "companies": companies,
                    "marketed": sum(1 for p in products if (p["status"] or "").lower() == "marketed"),
                    "capped": len(codes) > config.HC_MAX_CODES, "found": len(codes)}
    st = _status("Health Canada DPD", "Biosimilars (registrations in a reference market)",
                 "live" if ok else ("off" if not references else "down"),
                 f"{ok} reference molecules, {calls} requests" + (f"; {err}" if err and not ok else ""))
    return out, st


# ---------------------------------------------------------------------------
# Wikimedia pageviews
# ---------------------------------------------------------------------------
def wiki_attention(today):
    h = {"User-Agent": config.WIKI_USER_AGENT}
    end = today - dt.timedelta(days=1)
    start = end - dt.timedelta(days=59)
    out, ok, err = [], 0, ""
    for name, group in config.WIKI_ARTICLES:
        q = urllib.parse.urlencode({"action": "query", "titles": name, "redirects": 1, "format": "json"})
        status, data, e = _json("https://en.wikipedia.org/w/api.php?" + q, headers=h)
        title = None
        if status == 200:
            for pid, page in ((data.get("query") or {}).get("pages") or {}).items():
                if pid != "-1" and "missing" not in page:
                    title = page.get("title")
        if not title:
            out.append({"name": name, "group": group, "title": None, "last30": None, "prev30": None})
            err = err or e or f"no article for {name}"
            continue
        art = urllib.parse.quote(title.replace(" ", "_"), safe="")
        url = (f"https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/"
               f"{art}/daily/{_ymd(start)}/{_ymd(end)}")
        status, data, e = _json(url, headers=h)
        time.sleep(0.1)
        if status != 200:
            err = e
            out.append({"name": name, "group": group, "title": title, "last30": None, "prev30": None})
            continue
        ok += 1
        views = [it.get("views", 0) for it in data.get("items", [])]
        out.append({"name": name, "group": group, "title": title,
                    "url": "https://en.wikipedia.org/wiki/" + art,
                    "last30": sum(views[-30:]), "prev30": sum(views[:-30])})
    st = _status("Wikimedia pageviews", "CDMO & CRO market (brand attention)",
                 "live" if ok else "down", f"{ok} of {len(config.WIKI_ARTICLES)} articles" + (f"; {err}" if err and not ok else ""))
    return out, st


# ---------------------------------------------------------------------------
# World Bank and WHO
# ---------------------------------------------------------------------------
def country_context():
    isos = sorted(set(config.COUNTRY_ISO3.values()))
    by_iso = {iso: {} for iso in isos}
    ok, err = 0, ""
    for field, code in config.WB_INDICATORS.items():
        url = (f"https://api.worldbank.org/v2/country/{';'.join(isos)}/indicator/{code}"
               "?format=json&mrnev=1&per_page=500")
        status, data, e = _json(url)
        if status != 200 or not isinstance(data, list) or len(data) < 2:
            err = e or "unexpected reply"
            continue
        ok += 1
        for row in data[1] or []:
            iso = row.get("countryiso3code")
            if iso in by_iso and row.get("value") is not None:
                by_iso[iso][field] = row["value"]
                by_iso[iso][field + "_year"] = row.get("date")
    st_wb = _status("World Bank (WDI)", "Markets (population, health spend per person)",
                    "live" if ok else "down", f"{ok} of {len(config.WB_INDICATORS)} indicators" + (f"; {err}" if err and not ok else ""))
    # WHO first for the UHC index; the World Bank copy above is the fallback.
    status, data, e = _json(config.WHO_UHC_URL, timeout=40)
    who_n = 0
    if status == 200 and isinstance(data, dict):
        latest = {}
        for row in data.get("value", []) or []:
            iso, year, val = row.get("SpatialDim"), row.get("TimeDim"), row.get("NumericValue")
            if iso in by_iso and val is not None and (iso not in latest or year > latest[iso][0]):
                latest[iso] = (year, val)
        for iso, (year, val) in latest.items():
            by_iso[iso]["uhc_index"], by_iso[iso]["uhc_index_year"], by_iso[iso]["uhc_source"] = val, year, "WHO"
            who_n += 1
    st_who = _status("WHO Global Health Observatory", "Markets (UHC service coverage index)",
                     "live" if who_n else "down",
                     f"{who_n} countries" if who_n else f"{e or 'no data'}; using the World Bank copy of the WHO index")
    return by_iso, [st_wb, st_who]
