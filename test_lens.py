"""
test_lens.py: regression cases for lens.py and portfolio.py.

Run by hand before every upload:   python test_lens.py
The app never imports this file.
"""

import datetime as dt
import sys

import config
import lens
import portfolio

BUILD = "2026-12-07.b8"

# --- Therapy area: (conditions, title, expected) ----------------------------
TA = [
    (["Non-small Cell Lung Cancer"], "", "oncology"),
    (["Diffuse Large B-cell Lymphoma"], "", "oncology"),
    (["Multiple Myeloma"], "", "oncology"),
    (["HER2-positive Breast Cancer"], "", "oncology"),
    (["Hepatocellular Carcinoma"], "", "oncology"),
    (["Solid Tumors"], "", "oncology"),
    (["Type 2 Diabetes Mellitus"], "", "metabolic"),
    (["Obesity"], "", "metabolic"),
    (["Overweight or Obesity"], "", "metabolic"),
    (["MASH"], "", "metabolic"),
    (["Hypercholesterolemia"], "", "metabolic"),
    (["Diabetic Macular Edema"], "", "ophthalmology"),
    (["Neovascular Age-related Macular Degeneration"], "", "ophthalmology"),
    (["Diabetic Kidney Disease"], "", "cardiorenal"),
    (["Heart Failure"], "", "cardiorenal"),
    (["IgA Nephropathy"], "", "cardiorenal"),
    (["Rheumatoid Arthritis"], "", "immunology"),
    (["Plaque Psoriasis"], "", "immunology"),
    (["Atopic Dermatitis"], "", "immunology"),
    (["Ulcerative Colitis"], "", "immunology"),
    (["Systemic Lupus Erythematosus"], "", "immunology"),
    (["Lupus Nephritis"], "", "immunology"),
    (["Generalized Myasthenia Gravis"], "", "immunology"),
    (["Asthma"], "", "respiratory"),
    (["COPD"], "", "respiratory"),
    (["Alzheimer Disease"], "", "neuroscience"),
    (["Major Depressive Disorder"], "", "neuroscience"),
    (["Postoperative Pain"], "", "neuroscience"),
    (["Diabetic Peripheral Neuropathic Pain"], "", "neuroscience"),
    (["HIV-1 Infection"], "", "infectious"),
    (["Chronic Hepatitis B"], "", "infectious"),
    (["Influenza"], "Quadrivalent influenza vaccine", "infectious"),
    (["Hemophilia A"], "", "hematology_rare"),
    (["Sickle Cell Disease"], "", "hematology_rare"),
    (["Postmenopausal Osteoporosis"], "", "musculoskeletal"),
    (["Healthy Volunteers"], "PK similarity of HLX14 and Prolia", "musculoskeletal"),
    (["Healthy"], "Pharmacokinetics of proposed trastuzumab biosimilar", "oncology"),
    (["Healthy Volunteers"], "Food effect study of ABC-123", "other"),
]

# --- Modality: (name, type, expected) ---------------------------------------
MODALITY = [
    ("Trastuzumab deruxtecan", "DRUG", "adc"),
    ("Sacituzumab govitecan", "DRUG", "adc"),
    ("Pembrolizumab", "BIOLOGICAL", "mab"),
    ("Ivonescimab", "BIOLOGICAL", "mab"),
    ("Teclistamab", "BIOLOGICAL", "bispecific"),
    ("Glofitamab", "BIOLOGICAL", "bispecific"),
    ("Semaglutide", "DRUG", "peptide"),
    ("Tirzepatide", "DRUG", "peptide"),
    ("Mazdutide", "DRUG", "peptide"),
    ("Insulin glargine", "BIOLOGICAL", "protein"),
    ("Aflibercept", "BIOLOGICAL", "protein"),
    ("Etanercept", "BIOLOGICAL", "protein"),
    ("Pegfilgrastim", "BIOLOGICAL", "protein"),
    ("Epoetin alfa", "BIOLOGICAL", "protein"),
    ("Osimertinib", "DRUG", "small"),
    ("Metformin extended release tablets", "DRUG", "small"),
    ("Atorvastatin", "DRUG", "small"),
    ("Empagliflozin", "DRUG", "small"),
    ("Axicabtagene ciloleucel", "BIOLOGICAL", "cell"),
    ("CAR-T cells targeting BCMA", "BIOLOGICAL", "cell"),
    ("Onasemnogene abeparvovec", "GENETIC", "gene"),
    ("AAV gene therapy XYZ", "GENETIC", "gene"),
    ("Inclisiran", "DRUG", "oligo"),
    ("Nusinersen", "DRUG", "oligo"),
    ("Recombinant zoster vaccine", "BIOLOGICAL", "vaccine"),
    ("HRS-7535", "DRUG", "small"),
    ("SHR-A1811", "BIOLOGICAL", "biologic"),
    ("JS001", "", "unknown"),
]

# --- Programme kind: (title, lead_molecule_text, expected_kind, expected_ref[, sponsor])
KIND = [
    # Backbone drugs listed with brands or "or biosimilar" must not flag the trial
    ("Zilovertamab vedotin with R-CHP versus R-CHOP in untreated DLBCL", "Zilovertamab vedotin",
     "innovator", None, "Merck Sharp & Dohme LLC"),
    ("MK-1045 and rituximab in follicular lymphoma", "MK-1045", "innovator", None, "Merck Sharp & Dohme LLC"),
    ("AZD0120 versus standard therapy in multiple myeloma", "AZD0120", "innovator", None, "AstraZeneca"),
    ("Giredestrant plus pertuzumab and trastuzumab versus standard therapy", "giredestrant", "innovator", None, "Roche"),
    # Real biosimilar designs still caught
    ("A Study of DRL_RI in Rheumatoid Arthritis", "DRL_RI proposed rituximab biosimilar", "biosimilar", "rituximab", "Dr. Reddy's Laboratories Limited"),
    ("Efficacy of HLX11 compared with Perjeta in breast cancer", "HLX11", "biosimilar", "pertuzumab", "Henlius"),
    ("Ravulizumab versus eculizumab in PNH", "ravulizumab", "innovator", None, "AstraZeneca"),
    ("Eculizumab equivalence study of ABP 959 vs Soliris", "ABP 959", "biosimilar", "eculizumab", "Amgen"),
    ("Subcutaneous vs IV pembrolizumab: pharmacokinetic equivalence", "MK-3475A", "innovator", None, "Merck Sharp & Dohme LLC"),
    ("Ivonescimab versus pembrolizumab in NSCLC", "ivonescimab", "innovator", None, "Akeso"),
    ("A Study to Compare CT-P47 and Actemra in Rheumatoid Arthritis", "CT-P47", "biosimilar", "tocilizumab", "Celltrion"),
    ("Trastuzumab deruxtecan versus trastuzumab emtansine", "T-DXd", "innovator", None, "AstraZeneca"),
    ("Datopotamab deruxtecan vs chemotherapy, comparative study", "Dato-DXd", "innovator", None, "AstraZeneca"),
    ("Insulin glargine U300 versus glargine U100 comparison", "insulin glargine", "innovator", None, "Sanofi"),
    ("Semaglutide 7.2 mg versus 2.4 mg", "semaglutide", "innovator", None, "Novo Nordisk A/S"),
    ("A Study of HLX02 vs Herceptin in Breast Cancer: equivalence", "HLX02", "biosimilar", "trastuzumab"),
    ("Proposed biosimilar adalimumab in plaque psoriasis", "BAT-1406", "biosimilar", "adalimumab"),
    ("PK similarity of CT-P41 and US-licensed Prolia", "CT-P41", "biosimilar", "denosumab"),
    ("Comparative study of SB15 and Eylea in nAMD", "SB15", "biosimilar", "aflibercept"),
    ("Biosimilar insulin aspart in type 1 diabetes", "insulin aspart", "biosimilar", "insulin aspart"),
    ("Bioequivalence of metformin tablets under fasting conditions", "metformin", "generic", None),
    ("Phase 3 of trastuzumab deruxtecan in HER2-low breast cancer", "trastuzumab deruxtecan", "innovator", None),
    ("Pembrolizumab plus chemotherapy in NSCLC", "pembrolizumab", "innovator", None),
    ("A study of SHR-1701 in solid tumours", "SHR-1701", "innovator", None),
]

# --- Molecule cleaning: (raw, expected_display or None) ---------------------
MOLECULE = [
    ("Placebo", None),
    ("Matching placebo", None),
    ("Standard of care", None),
    ("Semaglutide 2.4 mg subcutaneous injection", "Semaglutide"),
    ("HRS-7535 tablets", "HRS-7535"),
    ("Tirzepatide (LY3298176)", "Tirzepatide"),
    ("Ivonescimab Injection", "Ivonescimab"),
    ("SHR-A1811 for injection", "SHR-A1811"),
]

# --- Sponsor merging: (a, b) must give the same key -------------------------
SAME_SPONSOR = [
    ("Jiangsu HengRui Medicine Co., Ltd.", "Jiangsu Hengrui Pharmaceuticals Co., Ltd."),
    ("Eli Lilly and Company", "Eli Lilly"),
    ("Hoffmann-La Roche", "Genentech, Inc."),
    ("Merck Sharp & Dohme LLC", "MSD"),
    ("Novo Nordisk A/S", "Novo Nordisk"),
    ("Akeso", "Akeso, Inc."),
    ("Innovent Biologics (Suzhou) Co. Ltd.", "Innovent Biologics"),
    ("BeiGene", "BeOne Medicines"),
]
DIFFERENT_SPONSOR = [
    ("Samsung Bioepis Co., Ltd.", "Celltrion"),
    ("Biocon Biologics", "Dr. Reddy's Laboratories Limited"),
    ("Akeso", "Alphamab"),
]
GLOBAL_KEY = [("Pfizer", True), ("Eli Lilly and Company", True), ("Merck KGaA, Darmstadt, Germany", True),
              ("Akeso", False), ("Jiangsu HengRui Medicine Co., Ltd.", False), ("Celltrion", False)]

# --- Phase: (phases, label, number) -----------------------------------------
PHASE = [
    (["PHASE3"], "Phase 3", 3), (["PHASE1", "PHASE2"], "Phase 1/2", 2),
    (["EARLY_PHASE1"], "Early phase 1", 0.5), ([], "Not stated", 0),
]

# --- Regions from countries -------------------------------------------------
COUNTRIES = [
    (["China", "United States"], ["china"], True),
    (["Korea, Republic of"], ["korea"], False),
    (["South Korea"], ["korea"], False),
    (["Türkiye"], ["mea"], False),
    (["Viet Nam", "Taiwan"], ["sea"], False),
    (["Australia", "New Zealand", "Japan"], ["japan", "anz"], False),
    (["India", "Germany"], ["india"], True),
    (["United States", "Canada"], [], True),
    (["Saudi Arabia", "Egypt", "South Africa"], ["mea"], False),
]

# --- News relevance: (title, source, kind, keep) ----------------------------
NEWS = [
    ("Samsung Biologics wins $1bn CDMO contract with Asian biotech", "Reuters", "search", True),
    ("Akeso licenses bispecific to US partner for $500m upfront", "Endpoints News", "search", True),
    ("Novotech opens new site network in India for biotech trials", "Clinical Leader", "search", True),
    ("WuXi Biologics customers weigh BIOSECURE exposure", "Fierce Pharma", "search", True),
    ("Celltrion biosimilar approval for denosumab in Korea", "Korea Biomedical Review", "search", True),
    ("Thermo Fisher expands Patheon sterile fill-finish capacity in Singapore", "BioSpectrum Asia", "search", True),
    ("Chinese biotech raises Series C for ADC pipeline", "BioSpace", "search", True),
    ("Vanguard raises stake in IQVIA Holdings", "MarketBeat", "search", False),
    ("CDMO Market Size to reach $300bn by 2032, CAGR 8%", "openPR", "search", False),
    ("Top 10 pharma stocks to buy now", "Motley Fool", "search", False),
    ("Medpace shares jump after analyst price target hike", "Investing.com", "search", False),
    ("City council approves new park", "Local News", "general", False),
]
ROUTING = [
    ("Henlius biosimilar approved in China", None, ["china"]),
    ("Biocon gets nod in India", None, ["india"]),
    ("Korean CDMO expands", None, ["korea"]),
    ("Singapore biomanufacturing grows", None, ["sea"]),
    ("Australian phase 1 boom", None, ["anz"]),
    ("Saudi Arabia localises biologics", None, ["mea"]),
    ("US FDA approves drug", None, ["global"]),
    ("CDMO signs deal", "india", ["india"]),
    ("Fine china and guinea pig study", None, ["global"]),
    ("MEA spokesperson briefing", None, ["global"]),
]
COMP = [
    ("ICON plc wins study", ["ICON"]), ("An iconic deal", []),
    ("George Clinical expands", ["Emerald Clinical Trials (ex-George Clinical)"]),
    ("Fujifilm Diosynth plant", ["Fujifilm Biotechnologies"]),
]
VOICE = [
    ("Our CRO keeps changing CRAs", "sponsor oversight is a mess", True),
    ("PPD site budget delays", "payments to sites are late", True),
    ("Valorant team wins", "game", False),
    ("Best pizza recipe", "dinner", False),
]


DEALS = [
    ("Akeso licenses bispecific to Summit for $500M upfront, up to $5 billion", {"upfront": 500.0, "total": 5000.0}),
    ("Hengrui inks $200 million licensing deal with US biotech", {"upfront": None, "total": 200.0}),
    ("Merck pays US$1.2bn up front for Chinese ADC rights", {"upfront": 1200.0, "total": 1200.0}),
    ("Biotech raises $100M Series B", None),
    ("Novotech opens site network in India", None),
]
REGISTRY_NAMES = [   # (registry name, account key it must match, or None)
    ("CELLTRION INC", "celltrion"), ("SAMSUNG BIOEPIS CO LTD", "samsung bioepis"),
    ("DR REDDYS LABS LTD", "dr reddys"), ("JIANGSU HENGRUI PHARMACEUTICALS CO LTD", "jiangsu hengrui"),
    ("AKESO BIOPHARMA INC", "akeso"), ("PFIZER LABS", "pfizer"), ("LUPIN LTD", None),
    ("SANDOZ INC", None),
]


def _trial(nct, sponsor, cond, iv, phases, countries, posted, kind_title="", itype="DRUG", extra_ivs=()):
    return lens.annotate_trial({
        "nct": nct, "title": kind_title or f"Study of {iv}", "conditions": cond, "keywords": [],
        "interventions": [{"type": itype, "name": iv, "other": []}] + list(extra_ivs), "phases": phases,
        "sponsor": sponsor, "sponsor_class": "INDUSTRY", "collaborators": [],
        "countries": countries, "start": posted, "first_posted": posted,
        "status": "RECRUITING", "enrollment": 100})


def _registry_checks(fail):
    n = 0
    for text, exp in DEALS:
        n += 1
        if lens.parse_deal(text) != exp:
            fail(f"DEAL       {text!r} got={lens.parse_deal(text)} expected={exp}")
    accts = [{"key": k, "slug": lens.slug(k), "name": k} for k in
             ("celltrion", "samsung bioepis", "dr reddys", "jiangsu hengrui", "akeso", "pfizer", "lupinex")]
    idx = lens.account_index(accts)
    for name, exp in REGISTRY_NAMES:
        n += 1
        got = lens.match_account(name, idx)
        if (got["key"] if got else None) != exp:
            fail(f"MATCH      {name!r} got={got and got['key']} expected={exp}")
    return n


def _portfolio_checks(fail):
    today = dt.date(2026, 12, 1)
    recent, old = "2026-09-01", "2023-01-01"
    trials = [
        _trial("N1", "Akeso, Inc.", ["NSCLC"], "Ivonescimab", ["PHASE3"], ["China", "Australia"], recent, itype="BIOLOGICAL"),
        _trial("N2", "Akeso", ["Lung cancer"], "Ivonescimab", ["PHASE2"], ["China"], old, itype="BIOLOGICAL"),
        _trial("N3", "Akeso", ["Psoriasis"], "Gumokimab", ["PHASE3"], ["China", "United States"], recent, itype="BIOLOGICAL"),
        _trial("N4", "Pfizer", ["Obesity"], "Danuglipron", ["PHASE2"], ["Japan", "Korea, Republic of"], old),
        _trial("N5", "Pfizer", ["Obesity"], "Danuglipron", ["PHASE2"], ["Japan"], old),
        _trial("N6", "Samsung Bioepis", ["Healthy"], "SB27", ["PHASE1"], ["Korea, Republic of"], recent,
               kind_title="PK similarity of SB27 and Keytruda", itype="BIOLOGICAL"),
        _trial("N7", "Celltrion", ["Healthy"], "CT-P51", ["PHASE3"], ["India", "Korea, Republic of"], recent,
               kind_title="Proposed biosimilar pembrolizumab vs Keytruda", itype="BIOLOGICAL"),
        _trial("N8", "Celltrion", ["Osteoporosis"], "CT-P41", ["PHASE3"], ["Korea, Republic of"], old,
               kind_title="Comparative study of CT-P41 and Prolia", itype="BIOLOGICAL"),
        _trial("N9", "US Only Co", ["Gout"], "X-1", ["PHASE2"], ["United States"], recent),
        _trial("N10", "Merck Sharp & Dohme LLC", ["DLBCL"], "Zilovertamab vedotin", ["PHASE3"], ["Japan"], recent,
               kind_title="Zilovertamab vedotin with R-CHP versus R-CHOP in DLBCL",
               extra_ivs=[{"type": "BIOLOGICAL", "name": "Rituximab", "other": ["Rituxan", "MabThera", "or approved biosimilar"]}]),
        _trial("N11", "Merck Sharp & Dohme LLC", ["Follicular lymphoma"], "MK-1045", ["PHASE2"], ["Korea, Republic of"], recent,
               kind_title="MK-1045 and rituximab in follicular lymphoma", itype="BIOLOGICAL",
               extra_ivs=[{"type": "BIOLOGICAL", "name": "Rituximab", "other": ["Rituxan", "biosimilar rituximab"]}]),
    ]
    trials.append(_trial("N12", "Innovent Biologics", ["Obesity"], "Mazdutide", ["PHASE3"], ["China"], recent))
    trials[-1]["primary_completion"] = "2027-03-01"
    trials.append(_trial("N13", "Innovent Biologics", ["Obesity"], "Mazdutide", ["PHASE3"], ["China"], recent))
    trials[0]["partners"] = ["Thermo Fisher (PPD/Patheon)"]
    trials[6]["partners"] = ["Novotech"]
    p = portfolio.build(trials, today)

    def acct(prefix):
        return next(a for a in p["accounts"] if a["key"].startswith(prefix))

    def _signal_check():
        a = acct("innovent")
        before = a["cdmo_score"]
        portfolio.score_accounts(p["accounts"], {a["slug"]: {"edgar": 1}})
        a = acct("innovent")
        ok = a["patheon_play"] == config.PATHEON_PLAYS["biosecure"] and a["cdmo_score"] > before
        portfolio.score_accounts(p["accounts"], {})
        return ok

    def _bios_news_check():
        a = acct("innovent")
        portfolio.score_accounts(p["accounts"], {a["slug"]: {"biosecure_news": 1,
                                 "biosecure_items": [{"title": "Innovent signs with WuXi Biologics", "url": "u"}]}})
        a = acct("innovent")
        ok = (a["patheon_play"] == config.PATHEON_PLAYS["biosecure"] and a["biosecure_via"] == ["news"]
              and a["components"]["patheon"]["supply_triggers"] >= 0.6)
        portfolio.score_accounts(p["accounts"], {})
        a = acct("innovent")
        return ok and not a["biosecure_via"] and not a["biosecure_items"]

    def _bios_trial_check():
        a = acct("pfizer")
        a["china_cdmo_partners"] = [("WuXi AppTec", 1)]
        portfolio.score_accounts(p["accounts"], {})
        ok = acct("pfizer")["biosecure_via"] == ["trial collaborator"] \
            and acct("pfizer")["patheon_play"] == config.PATHEON_PLAYS["biosecure"]
        acct("pfizer")["china_cdmo_partners"] = []
        portfolio.score_accounts(p["accounts"], {})
        return ok

    def _recall_check():
        a = acct("innovent")                    # has a phase 3 readout due
        portfolio.score_accounts(p["accounts"], {a["slug"]: {"recalls": 2}})
        ok = acct("innovent")["patheon_play"] == config.PATHEON_PLAYS["quality"]
        portfolio.score_accounts(p["accounts"], {})
        return ok and acct("innovent")["patheon_play"] == config.PATHEON_PLAYS["launch"]

    def _deal_check():
        a = acct("akeso")
        before = a["components"]["ppd"]["ability_to_pay"]
        portfolio.score_accounts(p["accounts"], {a["slug"]: {"deals": 1}})
        after = acct("akeso")["components"]["ppd"]["ability_to_pay"]
        portfolio.score_accounts(p["accounts"], {})
        return after > before
    checks = [
        ("kpis.trials counts APMEA only", p["kpis"]["trials"] == 12),
        ("MSD trials with rituximab backbone stay innovator",
         any(a["name"] == "MSD" and a["kind"] == "Innovator" and a["biosimilar_trials"] == 0 for a in p["accounts"])),
        ("matrix oncology all incl. biosimilars via reference", p["matrix"]["oncology"]["all"] == 6),
        ("matrix oncology china", p["matrix"]["oncology"]["china"] == 2),
        ("matrix oncology anz", p["matrix"]["oncology"]["anz"] == 1),
        ("matrix metabolic japan", p["matrix"]["metabolic"]["japan"] == 2),
        ("biosimilar pembrolizumab has 2 developers",
         any(b["reference"] == "pembrolizumab" and b["developers"] == 2 for b in p["biosimilars"])),
        ("denosumab biosimilar in musculoskeletal",
         any(b["reference"] == "denosumab" and b["ta"] == "musculoskeletal" for b in p["biosimilars"])),
        ("Akeso merged into one account",
         sum(1 for a in p["accounts"] if a["name"].lower().startswith("akeso")) == 1),
        ("Pfizer flagged global key", any(a["name"] == "Pfizer" and a["global_key"] for a in p["accounts"])),
        ("one biosimilar trial does not make an innovator 'Innovator + biosimilar'",
         all(a["kind"] != "Innovator + biosimilar" for a in p["accounts"] if a["biosimilar_trials"] < 2)),
        ("Celltrion is a biosimilar developer",
         any(a["name"].startswith("Celltrion") and a["kind"] == "Biosimilar developer" for a in p["accounts"])),
        ("scores within 0-100", all(0 <= a["score"] <= 100 and 0 <= a["cro_score"] <= 100
                                    and 0 <= a["cdmo_score"] <= 100 for a in p["accounts"])),
        ("Akeso outranks Pfizer", [a["name"] for a in p["accounts"]].index(
            next(a["name"] for a in p["accounts"] if a["name"].lower().startswith("akeso"))) <
         [a["name"] for a in p["accounts"]].index("Pfizer")),
        ("account_mentions finds Hengrui and Bioepis",
         [a["key"] for a in lens.account_mentions("Hengrui inks deal; Samsung Bioepis wins nod",
          [{"key": "jiangsu hengrui", "name": "Jiangsu Hengrui"}, {"key": "samsung bioepis", "name": "Samsung Bioepis"},
           {"key": "shanghai medical", "name": "Shanghai Medical"}])] == ["jiangsu hengrui", "samsung bioepis"]),
        ("single-trial sponsor unranked", all(a["rank"] is None for a in p["accounts"] if a["trials"] < 2)),
        ("ivonescimab highest phase 3", any(m["name"] == "Ivonescimab" and m["phase"] == 3 for m in p["molecules"])),
        ("Akeso mrct share 1/3", any(a["name"].lower().startswith("akeso") and abs(a["mrct_share"] - 1 / 3) < 1e-6
                                     for a in p["accounts"])),
        ("biosimilar takes reference modality",
         any(m["name"] == "CT-P41" and m["modality"] == "mab" for m in p["molecules"])),
        ("catalysts only phase 2/3 inside the window",
         [c["nct"] for c in portfolio.catalysts([dict(t, primary_completion=pc) for t, pc in zip(
             trials, ["2027-03-01", "2026-12-15", "2030-01-01", "2027-01-01", "2026-06-01",
                      "2027-02-01", "2027-02-01", "", "2027-01-01"])], today)] == ["N2", "N4", "N7", "N1"]),
        ("markets counts trials per country",
         next(r for r in portfolio.markets(trials, {"KOR": {"population": 51_000_000}})
              if r["country"] == "Korea, Republic of")["trials"] == 5),
        ("markets trials per million",
         next(r for r in portfolio.markets(trials, {"KOR": {"population": 50_000_000}})
              if r["country"] == "Korea, Republic of")["trials_per_m"] == 0.1),
        ("weights sum to 1", abs(sum(config.PPD_WEIGHTS.values()) - 1) < 1e-9
         and abs(sum(config.PATHEON_WEIGHTS.values()) - 1) < 1e-9),
        ("Pfizer gets the global key account expansion play",
         acct("pfizer")["ppd_play"] == config.PPD_PLAYS["global_key"]),
        ("Akeso (US/EU trials, phase 3) gets the global phase 3 play",
         acct("akeso")["ppd_play"] == config.PPD_PLAYS["global_build"]),
        ("global key account outsourcing need is 0.3",
         acct("pfizer")["components"]["ppd"]["outsourcing_need"] == 0.3),
        ("Thermo Fisher collaborator is an existing relationship, not a rival",
         acct("akeso")["existing_relationship"] and not acct("akeso")["rival_partners"]
         and acct("akeso")["winnability"] == "existing"),
        ("Novotech collaborator is a rival", acct("celltrion")["rival_partners"] == [("Novotech", 1)]
         and acct("celltrion")["winnability"] == "rival"),
        ("a SEC/WuXi signal switches the Patheon play to de-risk and raises the score", _signal_check()),
        ("a deal raises PPD ability to pay", _deal_check()),
        ("APMEA country split drops Europe and the Americas",
         lens.split_apmea(["Argentina", "Australia", "Belgium", "China", "South Africa", "Israel", "United States"])
         == (["Australia", "China", "South Africa", "Israel"], 3)),
        ("a US recall outranks a phase 3 readout: quality remediation, then back to launch", _recall_check()),
        ("a news headline with WuXi switches the Patheon play to de-risk, and clears on re-score", _bios_news_check()),
        ("a WuXi trial collaborator switches the Patheon play to de-risk", _bios_trial_check()),
        ("Novotech is not a Chinese CDMO", acct("celltrion")["china_cdmo_partners"] == []),
        ("phase 3 readout gives the launch play", acct("innovent")["patheon_play"] == config.PATHEON_PLAYS["launch"]),
        ("every TA has a matrix row", set(p["matrix"]) == set(lens.TA_KEYS)),
        ("'other' TA is last", config.THERAPY_AREAS[-1]["key"] == "other"),
    ]
    for name, ok in checks:
        if not ok:
            fail(f"PORTFOLIO  {name}")
    return len(checks)


def _run():
    failures = []
    total = 0
    fail = failures.append

    for cond, title, exp in TA:
        total += 1
        got = lens.therapy_area(cond, [], title)
        if got != exp:
            fail(f"TA         {cond} {title!r} got={got} expected={exp}")
    for name, itype, exp in MODALITY:
        total += 1
        got = lens.modality(name, itype)
        if got != exp:
            fail(f"MODALITY   {name!r} [{itype}] got={got} expected={exp}")
    for row in KIND:
        title, ivs, exp, ref = row[:4]
        sponsor = row[4] if len(row) > 4 else ""
        total += 1
        got = lens.programme_kind(title, ivs, (), sponsor)
        if row[0].startswith("Bioequivalence"):
            got = lens.programme_kind(title, ivs, (), sponsor, ivs)
        if got != (exp, ref):
            fail(f"KIND       {title!r} got={got} expected={(exp, ref)}")
    for raw, exp in MOLECULE:
        total += 1
        got = lens.clean_molecule(raw)[1]
        if got != exp:
            fail(f"MOLECULE   {raw!r} got={got!r} expected={exp!r}")
    for a, b in SAME_SPONSOR:
        total += 1
        ka, kb = lens.sponsor_key(a), lens.sponsor_key(b)
        if (ka[1] or ka[0]) != (kb[1] or kb[0]) and ka[0] != kb[0]:
            fail(f"SPONSOR    {a!r} and {b!r} not merged: {ka} vs {kb}")
    for a, b in DIFFERENT_SPONSOR:
        total += 1
        if lens.sponsor_key(a) == lens.sponsor_key(b):
            fail(f"SPONSOR    {a!r} and {b!r} wrongly merged")
    for name, exp in GLOBAL_KEY:
        total += 1
        key, alias = lens.sponsor_key(name)
        got = lens.is_global_key(alias or name, key)
        if got != exp:
            fail(f"GLOBALKEY  {name!r} got={got} expected={exp}")
    for phases, label, num in PHASE:
        total += 1
        if lens.phase_info(phases) != (label, num):
            fail(f"PHASE      {phases} got={lens.phase_info(phases)}")
    for countries, regions, mrct in COUNTRIES:
        total += 1
        got = (lens.regions_of_countries(countries), lens.is_mrct(countries))
        if got != (regions, mrct):
            fail(f"COUNTRY    {countries} got={got} expected={(regions, mrct)}")
    for title, src, kind, exp in NEWS:
        total += 1
        pts, why = lens.score(title, "", src)
        if lens.keep(pts, kind) != exp:
            fail(f"NEWS       {title!r} score={pts} why={why} expected keep={exp}")
    for title, home, exp in ROUTING:
        total += 1
        got = lens.route_regions(title, "", home)
        if got != exp:
            fail(f"ROUTING    {title!r} got={got} expected={exp}")
    for title, exp in COMP:
        total += 1
        if lens.competitors_named(title) != exp:
            fail(f"RIVAL      {title!r} got={lens.competitors_named(title)}")
    for title, body, exp in VOICE:
        total += 1
        if lens.voice_prefilter(title, body)[0] != exp:
            fail(f"VOICE      {title!r}")
    total += 1
    if lens.normalise_title("Akeso licenses drug - Endpoints News") != "akeso licenses drug":
        fail("TITLE      normalise_title")
    total += _registry_checks(fail)
    total += _portfolio_checks(fail)

    for f in failures:
        print("FAIL", f)
    print(f"\n{total - len(failures)} / {total} passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(_run())
