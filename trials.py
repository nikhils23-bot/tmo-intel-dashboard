"""
trials.py: live pipeline data from ClinicalTrials.gov (API v2, free, no key).

One paginated query per APMEA country for active, industry-sponsored,
interventional trials. Each study is cut down to a slim row straight away so
memory stays small on the free server. Rows from different country queries
are merged by NCT ID.

If the registry rejects the filter or the field list (HTTP 400), the next,
simpler setting from config.py is tried. The setting that worked is reported
on /sources, so an API change shows up as a note, not a dead dashboard.
"""

import json
import time
import urllib.parse

import config
import streams

BUILD = "2026-12-05.b3"


def _countries():
    seen, out = set(), []
    for r in config.REGIONS:
        for c in r["countries"]:
            if c not in seen:
                seen.add(c)
                out.append(c)
    return out


def _url(country, filt, fields, token=None):
    params = {
        "query.locn": config.COUNTRY_QUERY.get(country, country),
        "filter.overallStatus": config.CTGOV_STATUSES,
        "filter.advanced": filt,
        "fields": fields,
        "pageSize": config.CTGOV_PAGE_SIZE,
        "countTotal": "true",
        "format": "json",
    }
    if token:
        params["pageToken"] = token
    return config.CTGOV_URL + "?" + urllib.parse.urlencode(params)


def _get(d, *path, default=None):
    for p in path:
        if not isinstance(d, dict):
            return default
        d = d.get(p)
    return d if d is not None else default


def slim(study, queried_country):
    """Cut one API study down to the fields the dashboard uses.
    Returns None for studies that fail the local filters."""
    ps = study.get("protocolSection") or {}
    nct = _get(ps, "identificationModule", "nctId")
    if not nct:
        return None
    stype = _get(ps, "designModule", "studyType")
    if stype and stype != "INTERVENTIONAL":
        return None
    sclass = _get(ps, "sponsorCollaboratorsModule", "leadSponsor", "class")
    if sclass and sclass != "INDUSTRY":
        return None
    phases = _get(ps, "designModule", "phases", default=[]) or []
    if not any(p in config.KEEP_PHASES for p in phases):
        return None
    ivs = []
    for iv in _get(ps, "armsInterventionsModule", "interventions", default=[]) or []:
        ivs.append({"type": iv.get("type", ""), "name": iv.get("name", ""),
                    "other": (iv.get("otherNames") or [])[:5]})
    # Site countries come from the record. The queried country is used only
    # when the record lists none (a text match on a hospital name such as
    # "China Medical University, Taiwan" must not add China).
    countries = {loc["country"] for loc in
                 _get(ps, "contactsLocationsModule", "locations", default=[]) or []
                 if loc.get("country")}
    if not countries:
        countries = {queried_country}
    return {
        "nct": nct,
        "title": (_get(ps, "identificationModule", "briefTitle", default="") or "")[:300],
        "conditions": (_get(ps, "conditionsModule", "conditions", default=[]) or [])[:8],
        "keywords": (_get(ps, "conditionsModule", "keywords", default=[]) or [])[:8],
        "interventions": ivs[:8],
        "phases": phases,
        "sponsor": _get(ps, "sponsorCollaboratorsModule", "leadSponsor", "name", default="Unknown"),
        "sponsor_class": sclass or "",
        "collaborators": [c.get("name", "") for c in
                          _get(ps, "sponsorCollaboratorsModule", "collaborators", default=[]) or []][:6],
        "countries": sorted(countries),
        "start": _get(ps, "statusModule", "startDateStruct", "date", default=""),
        "first_posted": _get(ps, "statusModule", "studyFirstPostDateStruct", "date", default=""),
        "primary_completion": _get(ps, "statusModule", "primaryCompletionDateStruct", "date", default=""),
        "status": _get(ps, "statusModule", "overallStatus", default=""),
        "enrollment": _get(ps, "designModule", "enrollmentInfo", "count", default=None),
    }


def _fetch(url):
    status, body, err = streams.http_get(url, headers={"User-Agent": "tmo-intel-dashboard/2.0",
                                                         "Accept": "application/json"})
    if status != 200:
        return status, None, err or f"HTTP {status}"
    try:
        return 200, json.loads(body), ""
    except Exception as exc:
        return 0, None, "bad JSON: " + type(exc).__name__


def _negotiate(report):
    """Find a filter + field list the registry accepts, using a small country."""
    for fi, filt in enumerate(config.CTGOV_FILTERS):
        for si, fields in enumerate(config.CTGOV_FIELD_SETS):
            status, data, err = _fetch(_url("Singapore", filt, fields))
            time.sleep(config.CTGOV_SPACING)
            if status == 200:
                report["setting"] = {"filter": fi, "fields": si}
                if fi or si:
                    report["notes"].append(
                        f"ClinicalTrials.gov rejected the preferred settings; using filter #{fi + 1} "
                        f"and field set #{si + 1}. Some details (intervention types, all site "
                        "countries, sponsor class) may be missing.")
                return filt, fields
            report["notes"].append(f"settings filter #{fi + 1} / fields #{si + 1}: {err}")
            if status != 400:
                return None, None          # not a settings problem: registry down or blocked
    return None, None


def collect(progress=None):
    """Returns (rows, report). rows are slim, merged by NCT ID."""
    report = {"countries": [], "notes": [], "setting": None, "requests": 0}
    filt, fields = _negotiate(report)
    if not filt:
        report["notes"].append("ClinicalTrials.gov could not be reached; the pipeline views are empty this scan.")
        return [], report
    merged = {}
    countries = _countries()
    for i, country in enumerate(countries, 1):
        token, pages, got, total, err = None, 0, 0, None, ""
        while pages < config.CTGOV_MAX_PAGES_PER_COUNTRY:
            status, data, err = _fetch(_url(country, filt, fields, token))
            report["requests"] += 1
            time.sleep(config.CTGOV_SPACING)
            if status != 200:
                break
            pages += 1
            if total is None:
                total = data.get("totalCount")
            for s in data.get("studies", []) or []:
                row = slim(s, country)
                if not row:
                    continue
                got += 1
                prev = merged.get(row["nct"])
                if prev:
                    prev["countries"] = sorted(set(prev["countries"]) | set(row["countries"]))
                else:
                    merged[row["nct"]] = row
            token = data.get("nextPageToken")
            if not token:
                break
        report["countries"].append({"country": country, "registry_total": total, "kept": got,
                                    "pages": pages, "error": err if pages == 0 else "",
                                    "truncated": bool(token) and pages >= config.CTGOV_MAX_PAGES_PER_COUNTRY})
        if progress:
            progress(i, len(countries))
    return list(merged.values()), report
