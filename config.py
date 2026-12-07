"""
config.py: every list the dashboard runs on. The only file you should edit.

Biopharma services edition (build b2). The dashboard watches the biopharma
pipeline in Asia Pacific, the Middle East and Africa through three lenses:
  - therapy areas and the molecules in each (from live ClinicalTrials.gov data)
  - target accounts: the sponsors running that pipeline, ranked for clinical
    research (CRO) fit and for development & manufacturing (CDMO) fit
  - the CDMO / CRO market: rivals, deals, policy, and what practitioners say

Nothing in here is hand-maintained market data. These are rules and search
terms; every number on the dashboard is fetched live on each scan.

Editing tips
- Keep terms lowercase. Single words of 8 characters or fewer match only as
  whole words ("apac" does not match inside "capacity").
- If a term is also an ordinary word, add it to AMBIGUOUS_TERMS with phrases
  that mean "this is not the thing I want".
- A dead source shows up on /sources. Fix it by deleting its line here.
"""

BUILD = "2026-12-07.b8"

# ---------------------------------------------------------------------------
# 1. Regions (APMEA). Countries use ClinicalTrials.gov spellings; variants are
#    folded together by COUNTRY_ALIASES.
# ---------------------------------------------------------------------------
REGIONS = [
    {"key": "china", "label": "China", "short": "China",
     "countries": ["China", "Hong Kong", "Macau"],
     "edition": "US", "search_name": "China",
     "terms": ["china", "chinese", "mainland china", "prc", "beijing", "shanghai",
               "shenzhen", "guangzhou", "suzhou", "hangzhou", "nanjing", "wuhan",
               "chengdu", "tianjin", "jiangsu", "zhejiang", "guangdong", "hong kong",
               "macau", "nmpa", "wuxi", "cde"]},
    {"key": "japan", "label": "Japan", "short": "Japan",
     "countries": ["Japan"], "edition": "US", "search_name": "Japan",
     "terms": ["japan", "japanese", "tokyo", "osaka", "kyoto", "kobe", "yokohama", "pmda"]},
    {"key": "korea", "label": "South Korea", "short": "Korea",
     "countries": ["Korea, Republic of"], "edition": "US", "search_name": "Korea",
     "terms": ["south korea", "korea", "korean", "seoul", "incheon", "songdo", "mfds"]},
    {"key": "sea", "label": "Taiwan & Southeast Asia", "short": "Taiwan/SEA",
     "countries": ["Taiwan", "Singapore", "Malaysia", "Thailand", "Vietnam",
                   "Indonesia", "Philippines"],
     "edition": "SG", "search_name": "Singapore OR Taiwan OR Malaysia OR Thailand OR Vietnam",
     "terms": ["taiwan", "taiwanese", "taipei", "hsinchu", "singapore", "singaporean",
               "tuas", "biopolis", "malaysia", "malaysian", "kuala lumpur", "penang",
               "thailand", "thai", "bangkok", "vietnam", "vietnamese", "hanoi",
               "ho chi minh", "indonesia", "indonesian", "jakarta", "philippines",
               "filipino", "manila", "asean", "southeast asia", "south-east asia"]},
    {"key": "anz", "label": "Australia & New Zealand", "short": "ANZ",
     "countries": ["Australia", "New Zealand"], "edition": "AU",
     "search_name": "Australia OR \"New Zealand\"",
     "terms": ["australia", "australian", "melbourne", "brisbane", "queensland",
               "new south wales", "adelaide", "perth", "new zealand", "auckland",
               "therapeutic goods administration"]},
    {"key": "india", "label": "India & South Asia", "short": "India/SA",
     "countries": ["India", "Pakistan", "Bangladesh", "Sri Lanka", "Nepal"],
     "edition": "IN", "search_name": "India",
     "terms": ["india", "indian", "mumbai", "delhi", "new delhi", "bengaluru",
               "bangalore", "hyderabad", "pune", "chennai", "ahmedabad", "gujarat",
               "telangana", "genome valley", "cdsco", "icmr", "bioe3",
               "bangladesh", "dhaka", "sri lanka", "pakistan", "karachi", "lahore",
               "south asia"]},
    {"key": "mea", "label": "Middle East & Africa", "short": "MEA",
     "countries": ["Israel", "Turkey", "Saudi Arabia", "United Arab Emirates", "Qatar",
                   "Kuwait", "Oman", "Bahrain", "Jordan", "Lebanon", "Egypt", "Morocco",
                   "Tunisia", "Algeria", "South Africa", "Nigeria", "Kenya", "Ghana",
                   "Ethiopia", "Uganda", "Tanzania", "Zambia", "Zimbabwe", "Malawi",
                   "Mozambique", "Botswana", "Rwanda", "Senegal", "Cameroon",
                   "Burkina Faso", "Mali", "Côte D'Ivoire"],
     "edition": "ZA", "search_name": "Saudi OR UAE OR Israel OR Egypt OR Africa",
     "terms": ["middle east", "mena", "gcc", "gulf states", "saudi", "saudi arabia",
               "riyadh", "jeddah", "neom", "sfda", "uae", "united arab emirates",
               "emirati", "dubai", "abu dhabi", "qatar", "doha", "kuwait", "oman",
               "bahrain", "israel", "israeli", "tel aviv", "turkey", "türkiye",
               "turkiye", "turkish", "istanbul", "egypt", "egyptian", "cairo",
               "jordan", "amman", "morocco", "africa", "african", "south africa",
               "johannesburg", "cape town", "nigeria", "lagos", "kenya", "nairobi",
               "ethiopia", "ghana", "rwanda", "africa cdc", "sahpra", "nafdac"]},
]

# ClinicalTrials.gov sometimes spells a country differently.
COUNTRY_ALIASES = {
    "korea, republic of": "Korea, Republic of", "south korea": "Korea, Republic of",
    "republic of korea": "Korea, Republic of", "korea": "Korea, Republic of",
    "türkiye": "Turkey", "turkiye": "Turkey", "turkey": "Turkey",
    "viet nam": "Vietnam", "vietnam": "Vietnam",
    "taiwan, province of china": "Taiwan", "taiwan": "Taiwan",
    "hong kong": "Hong Kong", "macao": "Macau", "macau": "Macau",
    "tanzania, united republic of": "Tanzania", "united republic of tanzania": "Tanzania",
    "cote d'ivoire": "Côte D'Ivoire", "côte d'ivoire": "Côte D'Ivoire",
}
# Search name to send as query.locn, where it differs from the country.
COUNTRY_QUERY = {"Korea, Republic of": "Korea", "Côte D'Ivoire": "Ivory Coast"}

# Countries outside APMEA that mark a trial as multi-regional (MRCT).
WESTERN_MARKERS = ["United States", "Canada", "United Kingdom", "Germany", "France",
                   "Spain", "Italy", "Netherlands", "Belgium", "Poland", "Switzerland",
                   "Sweden", "Denmark", "Austria", "Czechia", "Hungary", "Ireland",
                   "Brazil", "Mexico", "Argentina"]

# ---------------------------------------------------------------------------
# 2. Therapy areas. First match wins, so the ORDER MATTERS: oncology before
#    haematology (lymphoma), ophthalmology before metabolic (diabetic macular
#    oedema), cardio-renal before metabolic (diabetic kidney disease).
#    Terms are matched against conditions, keywords and the trial title.
# ---------------------------------------------------------------------------
THERAPY_AREAS = [
    {"key": "oncology", "label": "Oncology", "terms": [
        "cancer", "carcinoma", "tumor", "tumour", "tumors", "tumours", "neoplasm",
        "neoplasms", "lymphoma", "leukemia", "leukaemia", "myeloma", "sarcoma",
        "melanoma", "glioma", "glioblastoma", "metastatic", "metastases", "malignant",
        "malignancy", "malignancies", "myelodysplastic", "nsclc", "sclc", "hcc",
        "oncology", "solid tumor", "solid tumors", "solid tumours", "adenocarcinoma",
        "mesothelioma", "neuroblastoma", "blastoma", "cholangiocarcinoma",
        "myelofibrosis", "mds", "aml", "cll", "dlbcl"]},
    {"key": "infectious", "label": "Infectious disease & vaccines", "terms": [
        "vaccine", "vaccines", "vaccination", "infection", "infections", "hiv",
        "hepatitis b", "hepatitis c", "hbv", "hcv", "influenza", "covid", "covid-19",
        "sars-cov-2", "rsv", "respiratory syncytial", "tuberculosis", "malaria",
        "dengue", "pneumococcal", "hpv", "herpes zoster", "shingles", "bacterial",
        "fungal", "sepsis", "pneumonia", "meningococcal", "rotavirus", "cytomegalovirus",
        "cmv", "zika", "chikungunya", "typhoid", "cholera", "rabies", "antibiotic",
        "antimicrobial"]},
    {"key": "ophthalmology", "label": "Ophthalmology", "terms": [
        "macular degeneration", "amd", "macular edema", "macular oedema", "retinal",
        "retinopathy", "glaucoma", "dry eye", "uveitis", "myopia", "retinitis",
        "geographic atrophy", "ophthalmic", "keratitis", "conjunctivitis", "presbyopia"]},
    {"key": "immunology", "label": "Immunology & inflammation", "terms": [
        "rheumatoid arthritis", "psoriasis", "psoriatic", "atopic dermatitis", "eczema",
        "lupus", "sle", "ulcerative colitis", "crohn", "crohn's", "inflammatory bowel",
        "ibd", "ankylosing spondylitis", "spondyloarthritis", "hidradenitis",
        "sjogren", "sjögren", "vasculitis", "myasthenia gravis", "urticaria",
        "alopecia areata", "vitiligo", "autoimmune", "systemic sclerosis",
        "scleroderma", "pemphigus", "dermatomyositis", "gout flare", "prurigo",
        "eosinophilic esophagitis", "celiac", "immune thrombocytopenia"]},
    {"key": "respiratory", "label": "Respiratory", "terms": [
        "asthma", "copd", "chronic obstructive pulmonary", "pulmonary fibrosis", "ipf",
        "bronchiectasis", "chronic cough", "rhinitis", "nasal polyps",
        "rhinosinusitis", "interstitial lung"]},
    {"key": "neuroscience", "label": "Neuroscience & pain", "terms": [
        "alzheimer", "alzheimer's", "parkinson", "parkinson's", "dementia", "epilepsy",
        "seizure", "seizures", "migraine", "multiple sclerosis", "amyotrophic",
        "als", "schizophrenia", "depression", "depressive", "bipolar", "anxiety",
        "insomnia", "pain", "neuropathic", "neuropathy", "stroke", "spinal muscular",
        "huntington", "autism", "adhd", "neuromyelitis", "narcolepsy",
        "essential tremor", "anesthesia", "anaesthesia", "postoperative"]},
    {"key": "cardiorenal", "label": "Cardiovascular & renal", "terms": [
        "heart failure", "hypertension", "atrial fibrillation", "coronary",
        "myocardial", "cardiomyopathy", "atherosclerosis", "atherosclerotic",
        "thrombosis", "thromboembolism", "chronic kidney", "ckd", "nephropathy",
        "iga nephropathy", "dialysis", "renal", "kidney", "pulmonary arterial",
        "lipoprotein(a)", "cardiovascular", "angina", "aortic stenosis", "anticoagul"]},
    {"key": "metabolic", "label": "Metabolic & endocrine", "terms": [
        "diabetes", "diabetic", "obesity", "obese", "overweight", "weight management",
        "weight loss", "nash", "mash", "masld", "nafld", "steatohepatitis",
        "fatty liver", "dyslipidemia", "dyslipidaemia", "hypercholesterolemia",
        "hypercholesterolaemia", "hypertriglyceridemia", "metabolic", "insulin",
        "gout", "hyperuricemia", "growth hormone", "hypoglycemia", "thyroid",
        "glycemic", "glp-1", "hba1c"]},
    {"key": "hematology_rare", "label": "Haematology & rare disease", "terms": [
        "hemophilia", "haemophilia", "sickle cell", "thalassemia", "thalassaemia",
        "anemia", "anaemia", "paroxysmal nocturnal", "pnh", "thrombocytopenia",
        "rare disease", "fabry", "gaucher", "pompe", "duchenne", "amyloidosis",
        "lysosomal", "mucopolysaccharidosis", "von willebrand", "hereditary angioedema",
        "cystic fibrosis", "phenylketonuria", "achondroplasia"]},
    {"key": "musculoskeletal", "label": "Bone & musculoskeletal", "terms": [
        "osteoporosis", "osteoarthritis", "osteopenia", "bone loss", "fracture",
        "sarcopenia", "tendinopathy", "low back pain"]},
    {"key": "other", "label": "Other / unspecified", "terms": []},  # must stay last
]

# Healthy-volunteer trials (common for biosimilars) name no disease. The
# reference molecule then decides the therapy area.
HEALTHY_TERMS = ["healthy", "healthy volunteers", "healthy subjects",
                 "healthy participants", "healthy adult"]

# ---------------------------------------------------------------------------
# 3. Biosimilars: reference biologics (INN -> therapy area, brand names).
#    A trial is a biosimilar programme when it names "biosimilar", or names a
#    reference brand or INN together with an equivalence / similarity design.
# ---------------------------------------------------------------------------
REFERENCE_BIOLOGICS = {
    "trastuzumab": ("oncology", ["herceptin"]),
    "bevacizumab": ("oncology", ["avastin"]),
    "rituximab": ("oncology", ["rituxan", "mabthera"]),
    "pertuzumab": ("oncology", ["perjeta"]),
    "pembrolizumab": ("oncology", ["keytruda"]),
    "nivolumab": ("oncology", ["opdivo"]),
    "cetuximab": ("oncology", ["erbitux"]),
    "daratumumab": ("oncology", ["darzalex"]),
    "pegfilgrastim": ("oncology", ["neulasta"]),
    "filgrastim": ("oncology", ["neupogen"]),
    "adalimumab": ("immunology", ["humira"]),
    "etanercept": ("immunology", ["enbrel"]),
    "infliximab": ("immunology", ["remicade"]),
    "ustekinumab": ("immunology", ["stelara"]),
    "tocilizumab": ("immunology", ["actemra", "roactemra"]),
    "secukinumab": ("immunology", ["cosentyx"]),
    "golimumab": ("immunology", ["simponi"]),
    "omalizumab": ("respiratory", ["xolair"]),
    "vedolizumab": ("immunology", ["entyvio"]),
    "guselkumab": ("immunology", ["tremfya"]),
    "dupilumab": ("immunology", ["dupixent"]),
    "ocrelizumab": ("neuroscience", ["ocrevus"]),
    "natalizumab": ("neuroscience", ["tysabri"]),
    "eculizumab": ("hematology_rare", ["soliris"]),
    "denosumab": ("musculoskeletal", ["prolia", "xgeva"]),
    "teriparatide": ("musculoskeletal", ["forteo", "forsteo"]),
    "aflibercept": ("ophthalmology", ["eylea"]),
    "ranibizumab": ("ophthalmology", ["lucentis"]),
    "insulin glargine": ("metabolic", ["lantus", "toujeo"]),
    "insulin aspart": ("metabolic", ["novorapid", "novolog", "fiasp"]),
    "insulin lispro": ("metabolic", ["humalog"]),
    "semaglutide": ("metabolic", ["ozempic", "wegovy", "rybelsus"]),
    "liraglutide": ("metabolic", ["victoza", "saxenda"]),
    "dulaglutide": ("metabolic", ["trulicity"]),
    "evolocumab": ("cardiorenal", ["repatha"]),
    "epoetin alfa": ("hematology_rare", ["epogen", "eprex"]),
    "darbepoetin": ("hematology_rare", ["aranesp"]),
    "follitropin": ("other", ["gonal-f"]),
}
BIOSIMILAR_MARKERS = ["biosimilar", "biosimilars", "proposed biosimilar",
                      "biosimilarity", "similar biological", "follow-on biologic"]
# Strict designs: enough on their own when the reference INN is named.
EQUIVALENCE_MARKERS = ["equivalence", "pharmacokinetic similarity", "pk similarity",
                       "clinical similarity", "biosimilarity", "eu-sourced", "us-sourced",
                       "eu-approved", "us-licensed", "eu-authorised", "eu-authorized",
                       "reference product", "originator"]
# Comparison words: count only together with a reference BRAND name
# (biosimilar trials name the brand they copy; innovator trials use the INN).
COMPARE_WORDS = ["compare", "compared", "comparing", "comparative", "comparison",
                 "versus", "vs", "vs.", "similarity", "equivalent", "head-to-head"]
# The originator of each reference biologic (cleaned sponsor keys). Its own
# trials of the molecule (new formulations, new indications) are innovator work.
REFERENCE_ORIGINATORS = {
    "trastuzumab": ["roche", "chugai"], "bevacizumab": ["roche", "chugai"], "rituximab": ["roche", "biogen"],
    "pertuzumab": ["roche"], "pembrolizumab": ["msd", "merck sharp dohme"], "nivolumab": ["bristol myers squibb", "ono"],
    "cetuximab": ["merck kgaa", "eli lilly"], "daratumumab": ["johnson & johnson", "janssen"],
    "pegfilgrastim": ["amgen", "kyowa kirin"], "filgrastim": ["amgen", "kyowa kirin"],
    "adalimumab": ["abbvie", "eisai"], "etanercept": ["amgen", "pfizer"],
    "infliximab": ["johnson & johnson", "janssen", "mitsubishi tanabe"], "ustekinumab": ["johnson & johnson", "janssen"],
    "tocilizumab": ["roche", "chugai"], "secukinumab": ["novartis"], "golimumab": ["johnson & johnson", "janssen", "mitsubishi tanabe"],
    "omalizumab": ["novartis", "roche"], "vedolizumab": ["takeda"], "guselkumab": ["johnson & johnson", "janssen"],
    "dupilumab": ["sanofi", "regeneron"], "ocrelizumab": ["roche"], "natalizumab": ["biogen"],
    "eculizumab": ["alexion", "astrazeneca"], "denosumab": ["amgen", "daiichi sankyo"], "teriparatide": ["eli lilly"],
    "aflibercept": ["regeneron", "bayer", "sanofi"], "ranibizumab": ["roche", "novartis"],
    "insulin glargine": ["sanofi"], "insulin aspart": ["novo nordisk"], "insulin lispro": ["eli lilly"],
    "semaglutide": ["novo nordisk"], "liraglutide": ["novo nordisk"], "dulaglutide": ["eli lilly"],
    "evolocumab": ["amgen"], "epoetin alfa": ["amgen", "johnson & johnson", "janssen", "kyowa kirin"],
    "darbepoetin": ["amgen", "kyowa kirin"], "follitropin": ["merck kgaa"],
}
# A reference INN inside an ADC name is a different drug (trastuzumab deruxtecan).
ADC_PAYLOADS = ["deruxtecan", "emtansine", "vedotin", "govitecan", "mertansine", "tesirine",
                "ozogamicin", "mafodotin", "soravtansine", "tirumotecan", "duocarmazine", "rezetecan"]
# An account is labelled "Innovator + biosimilar" only with at least this many biosimilar trials.
MIN_BIOSIMILAR_TRIALS_FOR_LABEL = 2
GENERIC_MARKERS = ["bioequivalence", "bioequivalent", "generic", "fed conditions",
                   "fasting conditions", "two-way crossover", "2-way crossover"]

# ---------------------------------------------------------------------------
# 4. Modality rules. Checked in this order; first hit wins. "suffix" entries
#    match the END of a word (e.g. "mab" catches trastuzumab).
# ---------------------------------------------------------------------------
MODALITIES = [
    {"key": "cell", "label": "Cell therapy",
     "terms": ["car-t", "car t", "cart cells", "cell therapy", "nk cell", "tcr-t",
               "stem cell", "mesenchymal", "tumor infiltrating lymphocyte", "til therapy",
               "autologous", "allogeneic"],
     "suffix": ["leucel", "gene-leucel", "temcel"]},
    {"key": "gene", "label": "Gene therapy & viral vector",
     "terms": ["gene therapy", "aav", "lentiviral", "crispr", "base editing",
               "gene editing", "oncolytic virus", "oncolytic"],
     "suffix": ["vec", "parvovec", "gene"]},
    {"key": "oligo", "label": "Oligonucleotide / RNA",
     "terms": ["sirna", "antisense", "oligonucleotide", "aso"],
     "suffix": ["siran", "rsen", "nersen"]},
    {"key": "vaccine", "label": "Vaccine",
     "terms": ["vaccine", "vaccines"], "suffix": []},
    {"key": "adc", "label": "Antibody-drug conjugate",
     "terms": ["antibody-drug conjugate", "antibody drug conjugate", "adc"],
     "suffix": ["vedotin", "deruxtecan", "govitecan", "mertansine", "emtansine",
                "tesirine", "ozogamicin", "mafodotin", "soravtansine", "tirumotecan",
                "duocarmazine"]},
    {"key": "bispecific", "label": "Bispecific / multispecific",
     "terms": ["bispecific", "trispecific", "multispecific", "bite"],
     "suffix": ["tamab", "tamig"]},
    {"key": "mab", "label": "Monoclonal antibody",
     "terms": ["monoclonal antibody", "antibody", "biosimilar"],
     "suffix": ["mab"]},
    {"key": "protein", "label": "Recombinant / fusion protein",
     "terms": ["insulin", "fusion protein", "enzyme replacement", "recombinant",
               "somatropin", "somatrogon", "factor viii", "factor ix", "interferon"],
     "suffix": ["cept", "ase", "poetin", "grastim", "kinra", "ermin"]},
    {"key": "peptide", "label": "Peptide (incl. GLP-1)",
     "terms": ["peptide", "glp-1"],
     "suffix": ["tide", "glutide", "dutide", "pepide", "relin", "reotide", "tropin"]},
    {"key": "small", "label": "Small molecule",
     "terms": ["tablet", "tablets", "capsule", "capsules", "oral solution"],
     "suffix": ["nib", "lisib", "parib", "ciclib", "rafenib", "stat", "statin", "prazole",
                "sartan", "gliflozin", "gliptin", "vir", "previr", "buvir", "azole",
                "olol", "pril", "dipine", "afil", "oxacin", "mycin", "cillin",
                "triptan", "tinib", "lukast", "setron", "piprazole", "dronate",
                "fibrate", "xaban", "gatran", "platin", "taxel", "rubicin",
                "citabine", "uracil", "mide", "dine", "pine", "zole", "ine"]},
]
# Fallback by ClinicalTrials.gov intervention type when no rule fires.
MODALITY_BY_TYPE = {"BIOLOGICAL": "biologic", "GENETIC": "gene", "DRUG": "small",
                    "COMBINATION_PRODUCT": "small"}
UNKNOWN_MODALITY = "unknown"
MODALITY_LABELS = {m["key"]: m["label"] for m in MODALITIES}
MODALITY_LABELS[UNKNOWN_MODALITY] = "Not stated"
MODALITY_LABELS["biologic"] = "Biologic (type not stated)"

# Intervention names that are not investigational molecules.
NON_MOLECULES = ["placebo", "sham", "standard of care", "standard-of-care",
                 "best supportive care", "saline", "vehicle", "control",
                 "observation", "no intervention", "usual care", "physician's choice",
                 "investigator's choice", "chemotherapy", "radiotherapy", "radiation",
                 "surgery", "matching placebo", "dummy"]
# Approved backbone drugs. When a trial also names a code or a new molecule,
# the backbone is not treated as the trial's lead molecule.
BACKBONE_DRUGS = ["pembrolizumab", "nivolumab", "atezolizumab", "durvalumab",
                  "tislelizumab", "toripalimab", "sintilimab", "camrelizumab",
                  "carboplatin", "cisplatin", "oxaliplatin", "paclitaxel",
                  "nab-paclitaxel", "docetaxel", "gemcitabine", "pemetrexed",
                  "capecitabine", "fluorouracil", "5-fu", "irinotecan", "etoposide",
                  "cyclophosphamide", "doxorubicin", "bevacizumab", "trastuzumab",
                  "rituximab", "dexamethasone", "prednisone", "methotrexate",
                  "metformin", "lenalidomide", "leucovorin", "folfox", "folfiri",
                  "letrozole", "anastrozole", "fulvestrant", "enzalutamide",
                  "abiraterone", "osimertinib"]

# ---------------------------------------------------------------------------
# 5. Accounts (customers): name cleaning and scoring
# ---------------------------------------------------------------------------
# Words stripped from sponsor names so "Jiangsu HengRui Medicine Co., Ltd." and
# "Jiangsu Hengrui Pharmaceuticals Co., Ltd." become one account.
SPONSOR_STOPWORDS = ["co", "co.", "ltd", "ltd.", "limited", "inc", "inc.", "llc", "corp",
                     "corporation", "plc", "ag", "gmbh", "s.a.", "sa", "kk", "k.k.",
                     "pte", "pvt", "private", "group", "holdings", "holding",
                     "company", "the", "and", "&", "of", "pharmaceutical",
                     "pharmaceuticals", "pharma", "medicine", "medicines",
                     "biopharmaceutical", "biopharmaceuticals", "biopharma",
                     "biotechnology", "biotech", "therapeutics", "biosciences",
                     "bioscience", "biologics", "life", "sciences", "science",
                     "international", "industries", "industry", "laboratories", "labs", "lab",
                     "laboratory", "research", "development", "r&d", "usa", "us",
                     "global", "china", "japan", "korea", "india"]
# Explicit merges where name cleaning is not enough. cleaned key -> account name.
SPONSOR_ALIASES = {
    "hoffmann la roche": "Roche", "genentech": "Roche", "chugai": "Chugai (Roche)",
    "merck sharp dohme": "MSD", "msd": "MSD",
    "janssen": "Johnson & Johnson", "janssen research": "Johnson & Johnson",
    "johnson johnson": "Johnson & Johnson",
    "astrazeneca": "AstraZeneca", "medimmune": "AstraZeneca",
    "bristol myers squibb": "Bristol Myers Squibb", "celgene": "Bristol Myers Squibb",
    "eli lilly": "Eli Lilly", "lilly": "Eli Lilly",
    "glaxosmithkline": "GSK", "gsk": "GSK", "viiv healthcare": "GSK",
    "novo nordisk a s": "Novo Nordisk", "novo nordisk": "Novo Nordisk",
    "boehringer ingelheim": "Boehringer Ingelheim",
    "sanofi": "Sanofi", "genzyme": "Sanofi",
    "daiichi sankyo": "Daiichi Sankyo", "daiichi sankyo co": "Daiichi Sankyo",
    "jiangsu hengrui": "Jiangsu Hengrui", "hengrui": "Jiangsu Hengrui",
    "beigene": "BeOne Medicines", "beone": "BeOne Medicines",
    "shanghai henlius": "Henlius", "henlius": "Henlius",
    "samsung bioepis": "Samsung Bioepis", "celltrion": "Celltrion",
    "biocon biologics": "Biocon Biologics", "biocon": "Biocon Biologics",
}
# Global key accounts: usually covered by global preferred-provider deals, so
# their regional outsourcing headroom is scored lower (not excluded).
GLOBAL_KEY_ACCOUNTS = ["Pfizer", "Roche", "Novartis", "MSD", "AstraZeneca",
                       "Johnson & Johnson", "Sanofi", "GSK", "AbbVie",
                       "Bristol Myers Squibb", "Eli Lilly", "Novo Nordisk", "Amgen",
                       "Bayer", "Boehringer Ingelheim", "Takeda", "Gilead",
                       "Astellas", "Daiichi Sankyo", "Merck KGaA", "Regeneron",
                       "Vertex", "Biogen", "Otsuka", "Eisai", "Chugai (Roche)"]

MIN_TRIALS_FOR_RANKING = 2
NEW_WINDOW_DAYS = 365          # "new" trials for momentum
FRESH_WINDOW_DAYS = 90         # "new this quarter" on the overview

# ---------------------------------------------------------------------------
# Account scoring: one score per business, each answering its own question.
#   PPD (CRO):      who will award a large clinical study in the next
#                   12-18 months, and can we win it?
#   Patheon (CDMO): who will need outside manufacturing capacity, in our
#                   modalities, soon?
# Weights in each set must add up to 1.0. Every input is live data.
# ---------------------------------------------------------------------------
PPD_WEIGHTS = {
    "clinical_demand": 0.25,     # trials weighted by phase, enrolment and therapy-area priority
    "next_award": 0.25,          # phase 2 readouts due in 12 months (x2) + trials started in 12 months
    "global_complexity": 0.15,   # share of trials also in US/Europe + number of APMEA countries
    "outsourcing_need": 0.20,    # sponsor segment (see PPD_OUTSOURCING)
    "ability_to_pay": 0.10,      # licensing / funding deal in the news, or a recent US approval
    "winnability": 0.05,         # existing PPD/Patheon collaborator vs a rival CRO named
}
PATHEON_WEIGHTS = {
    "late_demand": 0.25,         # molecules in phase 3 (x1) and phase 2 (x0.5)
    "launch_proximity": 0.20,    # phase 3 readouts due in 18 months + recent US NDA/BLA approvals (x2)
    "supply_triggers": 0.20,     # named with a Chinese CDMO in SEC filings; out-licensing deal; US recall
    "modality_fit": 0.10,        # see MODALITY_FIT
    "make_or_buy": 0.10,         # see PATHEON_MAKE_OR_BUY
    "global_supply": 0.10,       # share of trials also in US/Europe (needs FDA/EMA-grade supply)
    "apac_proximity": 0.05,      # share of trials near Patheon's APAC sites (see PATHEON_APAC_REGIONS)
}

# PPD therapy-area priority. Defaults reflect where PPD shows the most public
# depth (infectious disease and vaccines, oncology/haematology, immunology,
# rare disease). They are assumptions: set them to the real priorities.
PPD_TA_WEIGHTS = {"oncology": 1.0, "infectious": 1.0, "immunology": 0.9, "hematology_rare": 0.9,
                  "metabolic": 0.8, "neuroscience": 0.8, "cardiorenal": 0.8, "respiratory": 0.6,
                  "ophthalmology": 0.6, "musculoskeletal": 0.6, "other": 0.5}
PHASE_WEIGHTS = {0.5: 0.5, 1: 1.0, 2: 2.0, 3: 3.0, 4: 1.0}
ENROLMENT_CAP = 2000            # enrolment adds up to 1x on top of the phase weight

# Sponsor segments
GOING_GLOBAL_MRCT_SHARE = 0.2   # a non-global-key sponsor with this share of US/EU trials is "going global"
PPD_OUTSOURCING = {"global_key": 0.3,     # buys through global preferred-provider deals: a different sale
                   "going_global": 1.0,   # APMEA sponsor taking trials to the US/EU: full-service CRO need
                   "other": 0.8}
PATHEON_MAKE_OR_BUY = {"global_key": 0.5,        # overflow, second source, US reshoring
                       "biosimilar_major": 0.4,  # large biosimilar developers mostly make in-house or via affiliates
                       "biosimilar_other": 0.8,
                       "other": 1.0}
BIOSIMILAR_MAJOR_TRIALS = 10    # a biosimilar developer with at least this many APMEA trials is a "major"
WINNABILITY = {"existing": 1.0, "none": 0.7, "rival": 0.3}
ABILITY_TO_PAY = {"signal": 1.0, "none": 0.3}

# Patheon modality fit. Biologics and sterile fill-finish (incl. GLP-1 peptides)
# highest; ADC conjugation is not featured on Patheon's public pages, so it is
# held at 0.7 until confirmed. Change to match real capacity.
MODALITY_FIT = {"mab": 1.0, "bispecific": 1.0, "peptide": 1.0, "protein": 0.9, "biologic": 0.9,
                "vaccine": 0.9, "gene": 0.9, "small": 0.8, "adc": 0.7, "cell": 0.7,
                "oligo": 0.5, "unknown": 0.5}
# Regions closest to Patheon's APAC sites (Suzhou clinical supply, Singapore
# sterile fill-finish, Brisbane biologics).
PATHEON_APAC_REGIONS = ["china", "sea", "anz"]

P2_READOUT_WINDOW_DAYS = 365
P3_READOUT_WINDOW_DAYS = 548

# Plays: the sale each account calls for (first rule that matches wins).
PPD_PLAYS = {"global_key": "Global key account expansion",
             "global_build": "Global phase 3 build-out",
             "regional": "Regional execution",
             "early": "Early development support"}
PATHEON_PLAYS = {"biosecure": "BIOSECURE de-risk / second source",
                 "transfer": "Partner tech transfer (out-licensed asset)",
                 "quality": "Quality remediation",
                 "launch": "Launch & commercial supply",
                 "clinical": "Clinical supply & process development"}
# Words too generic to identify an account in a news headline.
ACCOUNT_MATCH_SKIP = ["medical", "health", "healthcare", "hospital", "university", "capital",
                      "vision", "bio", "therapy", "innovation", "innovations", "china", "korea"]

# ---------------------------------------------------------------------------
# 6. ClinicalTrials.gov (API v2, free, no key)
# ---------------------------------------------------------------------------
CTGOV_URL = "https://clinicaltrials.gov/api/v2/studies"
CTGOV_STATUSES = "RECRUITING|NOT_YET_RECRUITING|ACTIVE_NOT_RECRUITING|ENROLLING_BY_INVITATION"
# Tried in order. If the registry rejects one (HTTP 400), the next is used and
# the fact is shown on /sources. The last ones are the documented minimum.
CTGOV_FILTERS = [
    "AREA[StudyType]INTERVENTIONAL AND AREA[LeadSponsorClass]INDUSTRY",
    "AREA[StudyType]INTERVENTIONAL",
]
CTGOV_FIELD_SETS = [
    "NCTId,BriefTitle,Condition,Keyword,InterventionType,InterventionName,"
    "InterventionOtherName,Phase,LeadSponsorName,LeadSponsorClass,CollaboratorName,"
    "LocationCountry,StartDate,StudyFirstPostDate,PrimaryCompletionDate,OverallStatus,EnrollmentCount",
    "NCTId,BriefTitle,OverallStatus,Phase,Condition,InterventionName,EnrollmentCount,"
    "StartDate,LeadSponsorName",
]
CTGOV_PAGE_SIZE = 1000
CTGOV_MAX_PAGES_PER_COUNTRY = 12
CTGOV_SPACING = 0.6           # seconds between requests (be polite)
KEEP_PHASES = {"EARLY_PHASE1", "PHASE1", "PHASE2", "PHASE3"}

# ---------------------------------------------------------------------------
# 7. Rivals: CDMO and CRO (checked 5 Dec 2026). Only starred names get a
#    news search each scan. "terms" are also used to spot rivals named as
#    trial collaborators (an incumbent signal on the account page).
# ---------------------------------------------------------------------------
COMPETITORS = [
    # CDMO
    {"name": "Samsung Biologics", "kind": "CDMO", "star": True,
     "terms": ["samsung biologics"], "query": '"Samsung Biologics"'},
    {"name": "WuXi Biologics", "kind": "CDMO", "star": True,
     "terms": ["wuxi biologics", "wuxi xdc"], "query": '"WuXi Biologics" OR "WuXi XDC"'},
    {"name": "WuXi AppTec", "kind": "CDMO", "star": True,
     "terms": ["wuxi apptec", "wuxi sta"], "query": '"WuXi AppTec"'},
    {"name": "Lonza", "kind": "CDMO", "star": True,
     "terms": ["lonza"], "query": '"Lonza"'},
    {"name": "Catalent", "kind": "CDMO", "star": True,
     "terms": ["catalent"], "query": '"Catalent"'},
    {"name": "Fujifilm Biotechnologies", "kind": "CDMO", "star": True,
     "terms": ["fujifilm diosynth", "fujifilm biotechnologies"],
     "query": '"Fujifilm Biotechnologies" OR "Fujifilm Diosynth"'},
    {"name": "AGC Biologics", "kind": "CDMO", "star": True,
     "terms": ["agc biologics"], "query": '"AGC Biologics"'},
    {"name": "Lotte Biologics", "kind": "CDMO", "star": True,
     "terms": ["lotte biologics"], "query": '"Lotte Biologics"'},
    {"name": "Syngene", "kind": "CDMO", "star": True,
     "terms": ["syngene"], "query": '"Syngene"'},
    {"name": "Piramal Pharma Solutions", "kind": "CDMO", "star": True,
     "terms": ["piramal pharma"], "query": '"Piramal Pharma"'},
    {"name": "Asymchem / Porton", "kind": "CDMO", "star": True,
     "terms": ["asymchem", "porton pharma", "porton advanced"],
     "query": '"Asymchem" OR "Porton Pharma"'},
    {"name": "Boehringer Ingelheim BioXcellence", "kind": "CDMO", "star": False,
     "terms": ["bioxcellence"]},
    {"name": "Aragen", "kind": "CDMO", "star": False, "terms": ["aragen"]},
    {"name": "Sai Life Sciences", "kind": "CDMO", "star": False, "terms": ["sai life sciences"]},
    {"name": "Siegfried", "kind": "CDMO", "star": False, "terms": ["siegfried"]},
    {"name": "Recipharm", "kind": "CDMO", "star": False, "terms": ["recipharm"]},
    # CRO
    {"name": "IQVIA", "kind": "CRO", "star": True,
     "terms": ["iqvia", "quintiles"], "query": '"IQVIA"'},
    {"name": "ICON", "kind": "CRO", "star": True,
     "terms": ["icon plc", "icon clinical"], "query": '"ICON plc"'},
    {"name": "Fortrea", "kind": "CRO", "star": True,
     "terms": ["fortrea"], "query": '"Fortrea"'},
    {"name": "Parexel", "kind": "CRO", "star": True,
     "terms": ["parexel"], "query": '"Parexel"'},
    {"name": "Syneos Health", "kind": "CRO", "star": False,
     "terms": ["syneos"]},
    {"name": "Medpace", "kind": "CRO", "star": True,
     "terms": ["medpace"], "query": '"Medpace"'},
    {"name": "Novotech", "kind": "CRO", "star": True,
     "terms": ["novotech"], "query": '"Novotech"'},
    {"name": "Tigermed", "kind": "CRO", "star": True,
     "terms": ["tigermed", "hangzhou tigermed"], "query": '"Tigermed"'},
    {"name": "Emerald Clinical Trials (ex-George Clinical)", "kind": "CRO", "star": True,
     "terms": ["emerald clinical", "george clinical"],
     "query": '"Emerald Clinical" OR "George Clinical"'},
    {"name": "Avance Clinical", "kind": "CRO", "star": True,
     "terms": ["avance clinical"], "query": '"Avance Clinical"'},
    {"name": "CMIC", "kind": "CRO", "star": False, "terms": ["cmic"]},
    {"name": "Linical", "kind": "CRO", "star": False, "terms": ["linical"]},
    {"name": "Caidya", "kind": "CRO", "star": False, "terms": ["caidya", "dmed"]},
    {"name": "Pharmaron", "kind": "CRO", "star": False, "terms": ["pharmaron"]},
    {"name": "Veeda", "kind": "CRO", "star": False, "terms": ["veeda"]},
    {"name": "Labcorp Drug Development", "kind": "CRO", "star": False,
     "terms": ["labcorp", "covance"]},
]

# The business the dashboard is about. Scored and searched, never a rival.
SUBJECT_TERMS = ["thermo fisher", "thermofisher", "patheon", "ppd", "pharma services group",
                 "fisher clinical services", "clario"]
SUBJECT_QUERIES = ['"Thermo Fisher" (Patheon OR PPD OR CDMO OR CRO)',
                   '"Patheon"', '"PPD" clinical research Thermo']

# ---------------------------------------------------------------------------
# 8. News relevance bands. Weight added once per band; two or more distinct
#    terms in a band add half its weight again.
# ---------------------------------------------------------------------------
BAND_WEIGHTS = {
    "SERVICES": 12, "COMPETITORS": 12, "SUBJECT": 12, "PIPELINE_EVENTS": 8,
    "DEALS": 7, "REGULATION": 6, "FUNDING": 6, "MODALITY": 5,
    "REPUTABLE_PRESS": 5, "BIOPHARMA_BASE": 3, "BUSINESS_VERBS": 3,
    "NOISE": -14, "WEAK_PUBLISHERS": -8, "LEARNED": 9,
}
BANDS = {
    "SERVICES": [
        "cdmo", "cdmos", "cro", "cros", "crdmo", "contract development",
        "contract manufacturing", "contract research", "outsourcing", "outsourced",
        "tech transfer", "technology transfer", "fill-finish", "fill finish",
        "biologics manufacturing", "drug substance", "drug product", "clinical supply",
        "clinical supplies", "clinical trial services", "site network",
        "manufacturing agreement", "supply agreement", "commercial manufacturing",
        "clinical manufacturing", "process development", "scale-up",
        "capacity expansion", "biomanufacturing", "biosimilar manufacturing",
    ],
    "PIPELINE_EVENTS": [
        "phase 1", "phase i", "phase 2", "phase ii", "phase 3", "phase iii",
        "first patient dosed", "first-in-human", "topline", "pivotal",
        "approval", "approves", "approved", "nda", "bla", "ind", "ind clearance",
        "filing", "marketing authorisation", "marketing authorization",
        "clinical trial application", "breakthrough therapy", "priority review",
        "biosimilar approval", "launch", "launches",
    ],
    "DEALS": [
        "licensing", "license agreement", "licence agreement", "out-license",
        "out-licensing", "in-license", "upfront", "milestone payments", "royalties",
        "acquisition", "acquire", "acquires", "acquired", "merger", "joint venture",
        "partnership", "collaboration", "commercialisation rights",
        "commercialization rights", "rights to", "deal", "newco",
    ],
    "REGULATION": [
        "fda", "usfda", "ema", "nmpa", "cde", "cdsco", "pmda", "mfds", "sfda",
        "tga", "sahpra", "biosecure", "gmp", "cgmp", "warning letter", "form 483",
        "inspection", "import alert", "tariff", "tariffs", "localisation",
        "localization", "local manufacturing", "price control",
        "volume-based procurement", "vbp", "most favored nation", "mfn",
    ],
    "FUNDING": [
        "series a", "series b", "series c", "series d", "ipo", "raises", "funding",
        "financing", "venture", "private placement", "hong kong listing", "star market",
        "layoffs", "restructuring",
    ],
    "MODALITY": [
        "antibody-drug conjugate", "adc", "bispecific", "monoclonal antibody",
        "biosimilar", "biosimilars", "glp-1", "peptide", "cell therapy", "car-t",
        "gene therapy", "mrna", "sirna", "oligonucleotide", "vaccine", "biologic",
        "biologics", "radiopharmaceutical", "small molecule",
    ],
    "REPUTABLE_PRESS": [
        "fierce pharma", "fierce biotech", "fiercepharma", "fiercebiotech",
        "endpoints", "biopharma dive", "biospace", "contract pharma",
        "outsourcing-pharma", "outsourced pharma", "pharmaceutical technology",
        "bioprocess international", "european pharmaceutical review", "stat",
        "statnews", "evaluate", "biospectrum", "express pharma", "pharmabiz",
        "ethealthworld", "korea biomedical review", "pharma japan", "nikkei asia",
        "caixin", "reuters", "bloomberg", "financial times", "clinical leader",
        "applied clinical trials", "pharmafocus asia", "pharma focus asia",
        "scrip", "pink sheet", "in vivo", "bioworld", "pharmaceutical executive",
        "zawya", "omnia health",
    ],
    "BIOPHARMA_BASE": [
        "biotech", "biotechnology", "biopharma", "biopharmaceutical", "pharma",
        "pharmaceutical", "pharmaceuticals", "drugmaker", "drug developer",
        "biologics", "clinical trial", "clinical trials", "therapy", "therapeutics",
        "molecule", "pipeline", "candidate", "oncology", "patients",
    ],
    "BUSINESS_VERBS": [
        "launches", "unveils", "invests", "investment", "expands", "expansion",
        "partners", "signs", "wins", "selects", "opens", "inaugurates", "breaks ground",
        "revenue", "earnings", "results", "quarter", "guidance",
    ],
    "NOISE": [
        "price target", "shares jump", "shares rise", "shares fall", "shares drop",
        "stock price", "stock forecast", "buy rating", "sell rating", "hold rating",
        "analyst rating", "upgraded to", "downgraded to", "raises stake in",
        "boosts stake in", "trims stake in", "cuts stake in", "lowers stake in",
        "acquires new position", "buys shares of", "sells shares of", "holdings in",
        "13f", "dividend", "stocks to buy", "top 10", "top 5", "market size", "cagr",
        "forecast to 2030", "forecast to 2032", "forecast to 2033", "forecast to 2034",
        "forecast to 2035", "market report", "market research report",
        "market to reach", "market is projected", "award-winning", "wins award",
        "awards ceremony", "recognized as", "recognised as", "best places to work",
        "salary", "job openings", "career advice", "horoscope", "recipe", "webinar",
        "sponsored", "obituary",
    ],
    "WEAK_PUBLISHERS": [
        "openpr", "ein presswire", "einpresswire", "marketbeat", "globe newswire",
        "globenewswire", "pr newswire", "prnewswire", "business wire",
        "businesswire", "accesswire", "newsfile", "benzinga", "zacks",
        "seeking alpha", "simply wall st", "investing.com", "motley fool",
        "fool.com", "tipranks", "defense world", "etf daily news", "ticker report",
        "american banking news", "market research future", "precedence research",
        "towards healthcare", "digital journal", "industry today", "medium.com",
        "linkedin", "yahoo finance", "msn", "stocktitan", "gurufocus",
        "insider monkey", "nasdaq.com", "marketscreener", "researchandmarkets",
    ],
}

AMBIGUOUS_TERMS = {
    "icon": ["iconic", "icon of", "app icon", "fashion icon", "style icon", "an icon"],
    "ppd": ["tuberculin", "ppd test", "ppd skin"],
    "stat": ["stat3", "stat6", "jak-stat"],
    "ind": ["ind vs", "ind-", "india vs"],
    "ipo": [],
    "cde": [],
    "cmic": [],
    "lonza": [],
    "mea": ["ministry of external affairs", "external affairs"],
    "guinea": ["guinea pig", "guinea pigs", "papua new guinea"],
    "china": ["fine china", "bone china"],
    "turkey": ["thanksgiving", "roast turkey", "turkey sandwich", "cold turkey"],
    "jordan": ["michael jordan", "air jordan", "jordan peterson"],
    "korea": ["north korea", "north korean"],
    "korean": ["north korean"],
    "wuxi": ["wuxi apptec", "wuxi biologics", "wuxi xdc", "wuxi sta"],
    "perth": ["perth, scotland", "perthshire"],
    "launch": ["launch event", "launch party"],
    "deal": ["big deal", "deal with it"],
    "aso": [],
    "adc": ["apparent diffusion coefficient"],
    "bite": ["insect bite", "dog bite", "snake bite", "bites"],
    "autologous": ["autologous fat", "autologous blood"],
}

# Thresholds (rule 5)
KEEP_THRESHOLD = 9          # general press
SEARCH_THRESHOLD = 11       # open Google News searches
SPECIALIST_THRESHOLD = 2    # specialist trade press
RIVAL_THRESHOLD = 9
NEAR_MISS_MARGIN = 9

# News topics shown as filters on the Market tab. First match is the topic.
NEWS_TOPICS = [
    {"key": "cdmo", "label": "CDMO & manufacturing",
     "terms": ["cdmo", "contract manufacturing", "manufacturing", "fill-finish",
               "fill finish", "drug substance", "capacity", "plant", "facility",
               "biomanufacturing", "tech transfer"]},
    {"key": "cro", "label": "CRO & clinical",
     "terms": ["cro", "contract research", "clinical trial", "clinical trials",
               "site network", "patient recruitment", "phase 1", "phase 2",
               "phase 3", "first patient"]},
    {"key": "biosimilars", "label": "Biosimilars",
     "terms": ["biosimilar", "biosimilars"]},
    {"key": "deals", "label": "Licensing & deals",
     "terms": ["licensing", "license agreement", "licence agreement", "upfront",
               "acquisition", "acquires", "merger", "rights to", "newco"]},
    {"key": "funding", "label": "Funding",
     "terms": ["series a", "series b", "series c", "ipo", "raises", "financing"]},
    {"key": "policy", "label": "Policy & regulation",
     "terms": ["biosecure", "tariff", "tariffs", "regulator", "nmpa", "cdsco",
               "pmda", "mfds", "sfda", "localisation", "localization", "policy",
               "most favored nation", "price"]},
]

# ---------------------------------------------------------------------------
# 9. News sources. Google News searches scoped to a site are the backbone.
# ---------------------------------------------------------------------------
BIOPHARMA_TOPIC = ("(CDMO OR CRO OR biosimilar OR biologics OR \"clinical trial\" OR "
                   "biotech OR pharmaceutical OR licensing)")
PUBLICATIONS = [
    {"name": "Fierce Pharma", "site": "fiercepharma.com", "kind": "specialist", "home": None},
    {"name": "Fierce Biotech", "site": "fiercebiotech.com", "kind": "specialist", "home": None},
    {"name": "Endpoints News", "site": "endpts.com", "kind": "specialist", "home": None},
    {"name": "BioPharma Dive", "site": "biopharmadive.com", "kind": "specialist", "home": None},
    {"name": "BioSpace", "site": "biospace.com", "kind": "specialist", "home": None},
    {"name": "Contract Pharma", "site": "contractpharma.com", "kind": "specialist", "home": None},
    {"name": "Outsourcing-Pharma", "site": "outsourcing-pharma.com", "kind": "specialist", "home": None},
    {"name": "Outsourced Pharma", "site": "outsourcedpharma.com", "kind": "specialist", "home": None},
    {"name": "Pharmaceutical Technology", "site": "pharmaceutical-technology.com", "kind": "specialist", "home": None},
    {"name": "BioProcess International", "site": "bioprocessintl.com", "kind": "specialist", "home": None},
    {"name": "European Pharmaceutical Review", "site": "europeanpharmaceuticalreview.com", "kind": "specialist", "home": None},
    {"name": "Clinical Leader", "site": "clinicalleader.com", "kind": "specialist", "home": None},
    {"name": "Applied Clinical Trials", "site": "appliedclinicaltrialsonline.com", "kind": "specialist", "home": None},
    {"name": "STAT News", "site": "statnews.com", "kind": "general", "home": None},
    {"name": "BioSpectrum Asia", "site": "biospectrumasia.com", "kind": "specialist", "home": None},
    {"name": "BioSpectrum India", "site": "biospectrumindia.com", "kind": "specialist", "home": "india"},
    {"name": "Express Pharma", "site": "expresspharma.in", "kind": "specialist", "home": "india"},
    {"name": "Pharmabiz", "site": "pharmabiz.com", "kind": "specialist", "home": "india"},
    {"name": "ETHealthworld", "site": "health.economictimes.indiatimes.com", "kind": "specialist", "home": "india"},
    {"name": "Korea Biomedical Review", "site": "koreabiomed.com", "kind": "specialist", "home": "korea"},
    {"name": "Pharma Focus Asia", "site": "pharmafocusasia.com", "kind": "specialist", "home": None},
    {"name": "Nikkei Asia", "site": "asia.nikkei.com", "kind": "general", "home": None, "topic": BIOPHARMA_TOPIC},
    {"name": "South China Morning Post", "site": "scmp.com", "kind": "general", "home": "china", "topic": BIOPHARMA_TOPIC},
    {"name": "Caixin Global", "site": "caixinglobal.com", "kind": "general", "home": "china", "topic": BIOPHARMA_TOPIC},
    {"name": "Zawya", "site": "zawya.com", "kind": "general", "home": "mea", "topic": BIOPHARMA_TOPIC},
    {"name": "Arabian Business", "site": "arabianbusiness.com", "kind": "general", "home": "mea", "topic": BIOPHARMA_TOPIC},
    {"name": "Omnia Health Insights", "site": "insights.omnia-health.com", "kind": "general", "home": "mea"},
    {"name": "MedicalBrief", "site": "medicalbrief.co.za", "kind": "general", "home": "mea"},
]
# Unverified direct feeds (fuller summaries). /sources shows which work.
DIRECT_FEEDS = [
    {"name": "Fierce Pharma", "url": "https://www.fiercepharma.com/rss/xml", "kind": "specialist", "home": None},
    {"name": "Fierce Biotech", "url": "https://www.fiercebiotech.com/rss/xml", "kind": "specialist", "home": None},
    {"name": "BioPharma Dive", "url": "https://www.biopharmadive.com/feeds/news/", "kind": "specialist", "home": None},
    {"name": "Express Pharma", "url": "https://www.expresspharma.in/feed/", "kind": "specialist", "home": "india"},
    {"name": "Korea Biomedical Review", "url": "https://www.koreabiomed.com/rss/allArticle.xml", "kind": "specialist", "home": "korea"},
]
GN_EDITIONS = {
    "US": "hl=en-US&gl=US&ceid=US:en", "IN": "hl=en-IN&gl=IN&ceid=IN:en",
    "SG": "hl=en-SG&gl=SG&ceid=SG:en", "AU": "hl=en-AU&gl=AU&ceid=AU:en",
    "ZA": "hl=en-ZA&gl=ZA&ceid=ZA:en",
}
NEWS_WINDOW_DAYS = 30
SPECIALIST_WINDOW = "when:14d"
SEARCH_WINDOW = "when:30d"

# Open searches (unquoted themes, rule 10)
GLOBAL_THEMES = [
    "CDMO biologics capacity Asia", "BIOSECURE Act WuXi CDMO customers",
    "biosimilar approval Asia", "China biotech out-licensing deal upfront",
    "Asia Pacific clinical trials CRO biotech", "Australia phase 1 clinical trials biotech",
    "ADC licensing deal China", "GLP-1 obesity pipeline Asia biotech",
    "bispecific antibody licensing Asia", "biotech funding Asia Series",
    "CRO consolidation acquisition", "CDMO acquisition 2026",
]
REGION_THEMES = {
    "china": ["China biotech licensing deal", "China CDMO customers BIOSECURE",
              "China biosimilar approval NMPA"],
    "japan": ["Japan biotech clinical trial drug loss", "Japan CDMO biologics investment"],
    "korea": ["Korea biosimilar Celltrion Samsung Bioepis", "Korea biotech licensing deal"],
    "sea": ["Singapore biomanufacturing investment", "Taiwan biotech clinical trial"],
    "anz": ["Australia biotech phase 1 trial", "Australia clinical trial CRO"],
    "india": ["India biosimilar approval", "India CDMO CRDMO biologics", "India clinical trials CRO"],
    "mea": ["Saudi Arabia pharmaceutical localisation biologics", "Middle East clinical trials",
            "Africa vaccine manufacturing"],
}

# ---------------------------------------------------------------------------
# 10. Practitioner voice (Reddit RSS only; see rule 9)
# ---------------------------------------------------------------------------
REDDIT_ENABLED = True
REDDIT_MAX_REQUESTS = 14
REDDIT_GIVE_UP_AFTER = 3
REDDIT_TIME_LIMIT = 900
REDDIT_SPACING = 20
REDDIT_RETRY_SLEEP = 45
REDDIT_SUBS = ["clinicalresearch", "biotech", "pharmaindustry", "biotechnology"]
REDDIT_QUERIES = [
    'PPD OR "Thermo Fisher"', "Patheon", "IQVIA OR ICON OR Parexel OR Fortrea",
    "Novotech OR Tigermed OR Medpace", "CDMO", "tech transfer", "CRO vendor",
    "sponsor oversight", "site budget", "CRA turnover", "biosimilar",
    "clinical trial Asia OR Australia OR India", "outsourcing", "fill finish",
]
REDDIT_USER_AGENT = "tmo-intel-dashboard/2.0 (weekly research digest; RSS only)"
VOICE_CONTEXT = [
    "cro", "cdmo", "sponsor", "site", "sites", "cra", "monitor", "monitoring",
    "trial", "trials", "study", "studies", "protocol", "vendor", "budget",
    "outsourcing", "manufacturing", "tech transfer", "batch", "gmp", "biosimilar",
    "pharma", "biotech", "clinical", "contract", "client", "pm", "project manager",
]
VOICE_OFFTOPIC = ["league of legends", "valorant", "fortnite", "minecraft", "nba", "nfl",
                  "premier league", "recipe", "dating"]
VOICE_SCREEN_FLOOR = 0.4

# YouTube Data API (same source as the GLP-1 tracker): industry videos and
# their viewer comments. As in the GLP-1 tracker, comment text is never
# stored: it is only passed to the model for the practitioner read.
YOUTUBE_ENABLED = True
YOUTUBE_MAX_RESULTS = 10
YOUTUBE_COMMENT_VIDEOS = 2          # per query, most relevant videos
YOUTUBE_COMMENTS_PER_VIDEO = 20
YOUTUBE_QUERIES = [
    {"q": "CDMO biologics Asia", "regionCode": "SG", "region": None},
    {"q": "biosimilar development Korea", "regionCode": "KR", "region": "korea"},
    {"q": "clinical trials Australia biotech phase 1", "regionCode": "AU", "region": "anz"},
    {"q": "clinical research India CRO", "regionCode": "IN", "region": "india"},
    {"q": "China biotech licensing deal", "regionCode": None, "region": "china"},
    {"q": "Japan drug loss clinical trials", "regionCode": "JP", "region": "japan"},
    {"q": "Saudi Arabia pharmaceutical manufacturing", "regionCode": "SA", "region": "mea"},
    {"q": "tech transfer CDMO", "regionCode": None, "region": None},
    {"q": "CRA life clinical research associate", "regionCode": None, "region": None},
    {"q": "BIOSECURE Act CDMO", "regionCode": None, "region": None},
    {"q": "ADC manufacturing CDMO", "regionCode": None, "region": None},
    {"q": "GLP-1 manufacturing capacity", "regionCode": None, "region": None},
]

# ---------------------------------------------------------------------------
# 11. Model use (Part 7). Prompts describe the business generically (rule 21).
# ---------------------------------------------------------------------------
BUSINESS_DESCRIPTION = (
    "a global contract development & manufacturing (CDMO) and contract research "
    "(CRO) provider, reviewing its Asia Pacific, Middle East and Africa biopharma customers"
)
TOP_ACCOUNTS_FOR_ANGLES = 15
STORIES_PER_BRIEF = 25
VOCAB_SAMPLE = 120
SCREEN_BATCH = 60
MIN_GAP_SECONDS = 7

# ---------------------------------------------------------------------------
# 12. Registries and reference data (the GLP-1 tracker's other sources)
# ---------------------------------------------------------------------------
# openFDA (Drugs@FDA approvals, NDC directory, FAERS, recalls). Free; an
# optional OPENFDA_API_KEY in Render raises the daily limit.
APPROVAL_WINDOW_DAYS = 548        # 18 months of original US approvals
RECALL_WINDOW_DAYS = 365
FAERS_WINDOW_DAYS = 365
OPENFDA_MAX_PAGES = 5
TOP_ACCOUNTS_FOR_REGISTRIES = 25  # accounts that get NDC and FAERS lookups

# PubMed (NCBI E-utilities): papers in the last 12 months per molecule.
PUBMED_MOLECULES = 40
PUBMED_SPACING = 0.4              # NCBI allows ~3 requests/second without a key

# SEC EDGAR full-text search: US filers naming these APMEA CDMOs/CROs.
# Needs SEC_USER_AGENT in Render ("Your Name your@email") per SEC policy.
EDGAR_QUERIES = ["WuXi Biologics", "WuXi AppTec", "Samsung Biologics", "Lotte Biologics",
                 "Syngene", "Piramal Pharma", "Asymchem", "Novotech", "Tigermed",
                 "BIOSECURE Act"]
EDGAR_FORMS = "10-K,10-Q,8-K,20-F,S-1"
# Filers naming these (Chinese CDMOs under BIOSECURE) get Patheon's supply-shift trigger.
EDGAR_TRIGGER_QUERIES = ["WuXi Biologics", "WuXi AppTec", "Asymchem"]

# BIOSECURE signal without SEC EDGAR: two free sources that need no key.
#  1. ClinicalTrials.gov: a Chinese CDMO/CRO listed as a collaborator on the account's trials.
#  2. News (Google News, 12 months): a headline naming the account together with WuXi,
#     Asymchem/Porton or BIOSECURE. Picked up from every news stream plus these searches.
BIOSECURE_CDMOS = ["WuXi Biologics", "WuXi AppTec", "Asymchem / Porton"]   # names as in COMPETITORS
BIOSECURE_TERMS = ["wuxi", "asymchem", "porton pharma", "porton advanced", "biosecure"]
BIOSECURE_NEWS_QUERIES = ['"BIOSECURE Act" biotech', '"BIOSECURE" manufacturing switch',
                          '"WuXi Biologics" agreement', '"WuXi XDC" collaboration',
                          '"WuXi AppTec" contract', '"Asymchem" OR "Porton Pharma" agreement']
BIOSECURE_NEWS_WINDOW = "when:1y"
BIOSECURE_NEWS_DAYS = 365
EDGAR_WINDOW_DAYS = 365
EDGAR_SPACING = 0.3

# Health Canada Drug Product Database: registrations of the most crowded
# biosimilar reference molecules in a reference market.
HC_MAX_REFERENCES = 10
HC_MAX_CODES = 10
HC_SPACING = 0.1

# Wikimedia pageviews: brand attention, last 30 days vs the 30 before.
# Names are looked up through Wikipedia's redirects, so a near title works.
WIKI_ARTICLES = [
    ("Thermo Fisher Scientific", "Thermo Fisher"), ("Patheon", "Thermo Fisher"),
    ("Pharmaceutical Product Development", "Thermo Fisher"),
    ("Samsung Biologics", "CDMO rival"), ("WuXi Biologics", "CDMO rival"),
    ("WuXi AppTec", "CDMO rival"), ("Lonza Group", "CDMO rival"), ("Catalent", "CDMO rival"),
    ("Fujifilm Diosynth Biotechnologies", "CDMO rival"), ("Syngene International", "CDMO rival"),
    ("IQVIA", "CRO rival"), ("ICON plc", "CRO rival"), ("Parexel", "CRO rival"),
    ("Medpace", "CRO rival"), ("Fortrea", "CRO rival"), ("Syneos Health", "CRO rival"),
    ("Tigermed", "CRO rival"), ("Novotech", "CRO rival"),
]
WIKI_USER_AGENT = "tmo-intel-dashboard/3.0 (weekly research digest)"

# World Bank (and WHO) country context for the Markets tab.
WB_INDICATORS = {"population": "SP.POP.TOTL", "health_spend_pc": "SH.XPD.CHEX.PC.CD",
                 "uhc_index": "SH.UHC.SRVS.CV.XD"}
WHO_UHC_URL = "https://ghoapi.azureedge.net/api/UHC_INDEX_REPORTED"
COUNTRY_ISO3 = {
    "China": "CHN", "Hong Kong": "HKG", "Macau": "MAC", "Japan": "JPN", "Korea, Republic of": "KOR",
    "Taiwan": "TWN", "Singapore": "SGP", "Malaysia": "MYS", "Thailand": "THA", "Vietnam": "VNM",
    "Indonesia": "IDN", "Philippines": "PHL", "Australia": "AUS", "New Zealand": "NZL",
    "India": "IND", "Pakistan": "PAK", "Bangladesh": "BGD", "Sri Lanka": "LKA", "Nepal": "NPL",
    "Israel": "ISR", "Turkey": "TUR", "Saudi Arabia": "SAU", "United Arab Emirates": "ARE",
    "Qatar": "QAT", "Kuwait": "KWT", "Oman": "OMN", "Bahrain": "BHR", "Jordan": "JOR",
    "Lebanon": "LBN", "Egypt": "EGY", "Morocco": "MAR", "Tunisia": "TUN", "Algeria": "DZA",
    "South Africa": "ZAF", "Nigeria": "NGA", "Kenya": "KEN", "Ghana": "GHA", "Ethiopia": "ETH",
    "Uganda": "UGA", "Tanzania": "TZA", "Zambia": "ZMB", "Zimbabwe": "ZWE", "Malawi": "MWI",
    "Mozambique": "MOZ", "Botswana": "BWA", "Rwanda": "RWA", "Senegal": "SEN", "Cameroon": "CMR",
    "Burkina Faso": "BFA", "Mali": "MLI", "Côte D'Ivoire": "CIV",
}

# Readouts: primary completions due in this window feed the Catalysts tab.
CATALYST_WINDOW_DAYS = 548

# Page sizes
PAGE_ROWS = 50
MAX_PANEL_STORIES = 60

# Collection
FEED_WORKERS = 8
RIVAL_WORKERS = 5
HTTP_TIMEOUT = 30
