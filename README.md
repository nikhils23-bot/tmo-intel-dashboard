# APMEA Biopharma Services Desk (build 2026-12-06.b4)

A weekly dashboard for the leadership of a CDMO / CRO business in Asia Pacific,
the Middle East and Africa. Flask app on Render.

## Tabs (each has its own link)

| Tab | Address | What it shows |
|---|---|---|
| Overview | `/` | CXO brief: headline, read and priorities; headline numbers; where to play (therapy areas by region); who to target (CRO fit, CDMO fit, biosimilar developers); what to watch (readouts, deals, rival moves, quality) |
| Therapy areas | `/therapy-areas`, `/therapy-areas/oncology?region=china` | Therapy area x region heat map; per area: trials, molecules, sponsors, phase and modality mix, read |
| Molecules | `/molecules` | Every lead molecule, filterable by area, region, phase, modality, innovator / biosimilar |
| Target accounts | `/accounts`, `/accounts/<name>` | Sponsors ranked for CRO fit and CDMO fit, with the score breakdown, molecules, trials and news |
| Catalysts | `/catalysts` | Phase 2/3 readouts with APMEA sites due in the next 3-18 months |
| Biosimilars | `/biosimilars` | Reference biologics, how many developers chase each, and Canadian registrations |
| Approvals & quality | `/approvals` | New US approvals (NDA/BLA/ANDA) for APMEA accounts; US recalls by APMEA firms |
| Markets | `/markets` | Per country: trials, phase 3, sponsors, population, health spend, UHC index |
| CDMO & CRO market | `/market` | Rival moves, SEC filers naming APMEA providers, brand attention, deal terms, news |
| Voice | `/voice` | Reddit posts and YouTube industry videos (comments read, never stored) |
| Sources | `/sources` | Live connector status, registry coverage by country, dead news sources, model |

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

## Known limits

- Trials registered only in China's CDE registry or India's CTRI are not in ClinicalTrials.gov,
  so domestic China and India programmes (especially biosimilars) are undercounted.
- Modality is inferred from drug names (-mab, -tide, -vedotin...). Code-named drugs fall back
  to the registry's drug or biological type.
- Account scores rank sponsors against each other. They cannot see existing contracts.
- A trial counts as biosimilar only if it says so, names a reference brand in a comparison, or uses an
  explicit equivalence design; never for the molecule's originator, and never for an ADC built on the
  reference antibody. "Innovator + biosimilar" needs at least two biosimilar trials.
- Direct RSS feeds in `DIRECT_FEEDS` are unverified; `/sources` shows which work.
- Registry names are matched to accounts by cleaned company name, so a subsidiary filing under
  another name (e.g. a US arm) can be missed. FAERS volume is a use proxy, not a safety rate.
- Drugs@FDA covers CDER products; vaccines and cell and gene therapies (CBER) are not in it.
- World Bank figures lag 2-3 years and do not cover Taiwan.
