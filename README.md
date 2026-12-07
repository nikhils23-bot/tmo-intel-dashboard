# APMEA Biopharma Services Desk (build 2026-12-07.b8)

A weekly dashboard for the leadership of a CDMO / CRO business in Asia Pacific,
the Middle East and Africa. Flask app on Render.

## Tabs (five main tabs; every page keeps its own link)

| Tab | Pages | What it shows |
|---|---|---|
| Overview | `/` | CXO brief: headline, read and priorities; six signal tiles (below); where to play; who to target for PPD and for Patheon; what to watch |
| Pipeline | `/therapy-areas`, `/molecules`, `/catalysts` | Therapy area x region heat map and area pages; every lead molecule; phase 2/3 readouts due |
| Accounts | `/accounts`, `/accounts/<name>`, `/approvals` | Sponsors scored separately for PPD and Patheon, with plays and score breakdowns; US approvals and recalls |
| Biosimilars | `/biosimilars` | Reference biologics, developer counts, Canadian registrations |
| Market | `/market`, `/markets`, `/voice` | Rivals, SEC filers, brand attention, deal terms, news; country context; practitioner voice |

`/sources` (live connectors and coverage) is linked from the masthead and footer.

## Account scoring (config.py: PPD_WEIGHTS, PATHEON_WEIGHTS)

**PPD: who will award a large clinical study in 12-18 months, and can we win it?**
Clinical demand 25% (phase x enrolment x therapy-area priority) · Next award 25% (phase 2 readouts in 12 months x2,
trials started in 12 months) · Global complexity 15% · Outsourcing need 20% (going global 1.0, other 0.8, global key 0.3) ·
Ability to pay 10% (deal or US approval) · Winnability 5% (existing collaborator 1.0, none 0.7, rival CRO 0.3).
Plays: Global phase 3 build-out · Regional execution · Early development support · Global key account expansion.

**Patheon: who will need outside manufacturing, in our modalities, soon?**
Late-stage demand 25% · Launch proximity 20% (phase 3 readouts in 18 months, US approvals x2) · Supply-shift triggers 20%
(licensing deal 0.7, US recall 0.5) · Modality fit 10% · Make-or-buy 10% ·
Global supply need 10% · APAC proximity 5% (China, Southeast Asia, Australia: near Suzhou, Singapore, Brisbane).
Plays (first that applies): Partner tech transfer · Quality remediation · Launch & commercial supply ·
Clinical supply & process development.

A "readout" is a phase 2 or 3 trial whose primary completion date (ClinicalTrials.gov: last patient's
primary-endpoint data collected) falls inside the window; topline results usually follow within a few months.

Therapy-area and modality weights are assumptions from public signals; set them to the real priorities in `config.py`.
Thermo Fisher named as a trial collaborator is shown as an existing relationship, never as a rival.

## Overview signal tiles (portfolio.board; settings BOARD_* in config.py)

Each tile is a decision with a direction and named accounts, not a raw count:
PPD **Phase 3 build-outs coming** (going-global sponsors with a phase 2 readout in 12 months) ·
Patheon **Heading to launch** (emerging sponsors, phase 3 readout in 18 months, core modalities) ·
Patheon **Supply-shift triggers** (licensing deal or US recall in 30 days) ·
**Where new trials are moving** and **Fastest-growing therapy area** (share of new trials, last 90 days vs the same 90 days a year ago) ·
**Rival moves** (30 days). No week-on-week comparison: each tile stands on the current scan.

## Data (all fetched live every scan; nothing hand-maintained)

The same sources as the GLP-1 tracker, turned to the CDMO / CRO question:

- **ClinicalTrials.gov v2**: active industry phase 1-3 trials with APMEA sites, incl. primary completion dates
- **openFDA**: Drugs@FDA approvals, NDC directory listings, FAERS report volume, drug recalls
- **SEC EDGAR full-text search**: US filers naming APMEA CDMOs/CROs (needs `SEC_USER_AGENT`)
- **PubMed (NCBI E-utilities)**: papers in the last 12 months per molecule
- **Health Canada Drug Product Database**: registrations per biosimilar reference molecule
- **Wikimedia pageviews**: brand attention for Thermo Fisher brands and rivals
- **World Bank** and **WHO Global Health Observatory**: population, health spend, UHC index
- **YouTube Data API**: industry videos and viewer comments (comment text never stored)
- **Google News RSS** and trade feeds: news, rival and account searches, deal terms parsed from headlines
- **Reddit RSS**: practitioner posts
- **Gemini**: briefs, account angles, vocabulary learning, post screening

Not used: Drugs.com (off in the GLP-1 tracker too; patient ratings do not bear on CDMO/CRO decisions).

## Files

All files can sit at the top level of the repository (no folders needed):
`config.py`, `lens.py`, `portfolio.py`, `trials.py`, `registries.py`, `collectors.py`, `streams.py`,
`brain.py`, `app.py`, `test_lens.py`, 14 `.html` templates, `style.css`,
`requirements.txt`, `render.yaml`. Only `config.py` should ever need editing.
Run `python test_lens.py` before each upload.

## Environment variables (Render)

Required: `GEMINI_API_KEY`, `YOUTUBE_API_KEY`, `SCAN_PASSWORD`, `PYTHON_VERSION=3.12.4`.
Needed for SEC EDGAR: `SEC_USER_AGENT` = your name and email (SEC policy).
Optional, for higher limits: `OPENFDA_API_KEY`, `NCBI_API_KEY`.

Optional persistent disk (paid instance): Render → the service → Disks → Add disk, mount path `/var/data`, 1 GB;
then Environment → `DATA_FILE=/var/data/data.json`. The last scan then survives deploys and restarts.

## Known limits

- Trials registered only in China's CDE registry or India's CTRI are not in ClinicalTrials.gov,
  so domestic China and India programmes (especially biosimilars) are undercounted.
- Modality is inferred from drug names (-mab, -tide, -vedotin...). Code-named drugs fall back
  to the registry's drug or biological type.
- Account scores rank sponsors against each other. They cannot see existing contracts.
- Accounts are not labelled innovator or biosimilar developer. Individual trials and molecules still are
  (for the Biosimilars tab and the molecule tables), by the rule below. There is no BIOSECURE signal or play;
  SEC EDGAR filings are shown on the Market tab for reference only and do not affect scores.
- A trial counts as biosimilar only from its title and its own lead molecule: the title or lead says
  "biosimilar", names a reference brand in a comparison, or uses an explicit equivalence design. Backbone
  drugs given alongside (rituximab in R-CHOP, listed "or approved biosimilar") never count; nor does the
  molecule's originator, nor an ADC built on the reference antibody.
- Quality remediation fires only for recalling firms that are also trial sponsors. Most APMEA firms with US
  recalls (OTC, toothpaste, API makers) run no registered trials, so they appear on `/approvals` but not as accounts.
- Direct RSS feeds in `DIRECT_FEEDS` are unverified; `/sources` shows which work.
- Registry names are matched to accounts by cleaned company name, so a subsidiary filing under
  another name (e.g. a US arm) can be missed. FAERS volume is a use proxy, not a safety rate.
- Drugs@FDA covers CDER products; vaccines and cell and gene therapies (CBER) are not in it.
- World Bank figures lag 2-3 years and do not cover Taiwan.
