from __future__ import annotations

import re
from typing import Dict, List, Set, Tuple


INSTITUTION_ALIASES: Dict[str, str] = {
    "cmu": "Carnegie Mellon University",
    "carnegie mellon": "Carnegie Mellon University",
    "mit": "Massachusetts Institute of Technology",
    "stanford": "Stanford University",
    "ucb": "University of California, Berkeley",
    "uc berkeley": "University of California, Berkeley",
    "berkeley": "University of California, Berkeley",
    "ucla": "University of California, Los Angeles",
    "ucsd": "University of California, San Diego",
    "ucsb": "University of California, Santa Barbara",
    "ucsf": "University of California, San Francisco",
    "uci": "University of California, Irvine",
    "ucd": "University of California, Davis",
    "uiuc": "University of Illinois Urbana-Champaign",
    "u of i": "University of Illinois Urbana-Champaign",
    "uw": "University of Washington",
    "uwash": "University of Washington",
    "ut austin": "University of Texas at Austin",
    "utaustin": "University of Texas at Austin",
    "gatech": "Georgia Institute of Technology",
    "georgia tech": "Georgia Institute of Technology",
    "gt": "Georgia Institute of Technology",
    "caltech": "California Institute of Technology",
    "cornell": "Cornell University",
    "cornell tech": "Cornell University",
    "princeton": "Princeton University",
    "harvard": "Harvard University",
    "columbia": "Columbia University",
    "upenn": "University of Pennsylvania",
    "penn": "University of Pennsylvania",
    "nyu": "New York University",
    "umich": "University of Michigan",
    "michigan": "University of Michigan",
    "uchicago": "University of Chicago",
    "yale": "Yale University",
    "brown": "Brown University",
    "duke": "Duke University",
    "jhu": "Johns Hopkins University",
    "johns hopkins": "Johns Hopkins University",
    "usc": "University of Southern California",
    "umd": "University of Maryland, College Park",
    "unc": "University of North Carolina at Chapel Hill",
    "uw madison": "University of Wisconsin-Madison",
    "wisc": "University of Wisconsin-Madison",
    "purdue": "Purdue University",
    "rice": "Rice University",
    "northwestern": "Northwestern University",
    "bu": "Boston University",
    "neu": "Northeastern University",
    "northeastern": "Northeastern University",
    "eth": "ETH Zurich",
    "eth zurich": "ETH Zurich",
    "ethz": "ETH Zurich",
    "epfl": "EPFL",
    "oxf": "University of Oxford",
    "oxford": "University of Oxford",
    "cambridge": "University of Cambridge",
    "ucl": "University College London",
    "imperial": "Imperial College London",
    "uoft": "University of Toronto",
    "toronto": "University of Toronto",
    "waterloo": "University of Waterloo",
    "ubc": "University of British Columbia",
    "mcgill": "McGill University",
    "mila": "Université de Montréal",
    "nus": "National University of Singapore",
    "ntu": "Nanyang Technological University",
    "hkust": "Hong Kong University of Science and Technology",
    "hku": "University of Hong Kong",
    "cuhk": "Chinese University of Hong Kong",
    "tsinghua": "Tsinghua University",
    "thu": "Tsinghua University",
    "清华大学": "Tsinghua University",
    "清华": "Tsinghua University",
    "pku": "Peking University",
    "北京大学": "Peking University",
    "北大": "Peking University",
    "sjtu": "Shanghai Jiao Tong University",
    "上海交通大学": "Shanghai Jiao Tong University",
    "上海交大": "Shanghai Jiao Tong University",
    "上交": "Shanghai Jiao Tong University",
    "zju": "Zhejiang University",
    "浙江大学": "Zhejiang University",
    "浙大": "Zhejiang University",
    "fudan": "Fudan University",
    "复旦大学": "Fudan University",
    "复旦": "Fudan University",
    "ustc": "University of Science and Technology of China",
    "中科大": "University of Science and Technology of China",
    "nju": "Nanjing University",
    "南京大学": "Nanjing University",
    "kaist": "Korea Advanced Institute of Science and Technology",
    "utokyo": "University of Tokyo",
    "mbzuai": "Mohamed bin Zayed University of Artificial Intelligence",
}

# Multilingual keywords used to verify that a web snippet actually refers to the target institution
INSTITUTION_KEYWORDS: Dict[str, List[str]] = {
    "Shanghai Jiao Tong University": ["sjtu", "shanghai jiao tong", "shanghai jiaotong", "上海交大", "上海交通大学"],
    "Tsinghua University": ["tsinghua", "thu", "清华"],
    "Peking University": ["peking", "pku", "北大", "北京大学"],
    "Zhejiang University": ["zhejiang", "zju", "浙大", "浙江大学"],
    "Fudan University": ["fudan", "复旦"],
    "University of Science and Technology of China": ["ustc", "中科大", "中国科学技术大学"],
    "Nanjing University": ["nanjing", "nju", "南京大学"],
    "National University of Singapore": ["nus", "national university of singapore", "新加坡国立"],
    "Nanyang Technological University": ["ntu", "nanyang technological", "南洋理工"],
    "Hong Kong University of Science and Technology": ["hkust", "港科大", "香港科技"],
    "University of Hong Kong": ["hku", "university of hong kong", "港大", "香港大学"],
    "Chinese University of Hong Kong": ["cuhk", "港中文", "香港中文"],
    "Carnegie Mellon University": ["cmu", "carnegie mellon"],
    "Massachusetts Institute of Technology": ["mit", "massachusetts institute of technology", "csail"],
    "Stanford University": ["stanford"],
    "University of California, Berkeley": ["berkeley", "ucb", "bair", "eecs.berkeley"],
    "ETH Zurich": ["eth zurich", "ethz"],
    "EPFL": ["epfl"],
    "University of Oxford": ["oxford"],
    "University of Cambridge": ["cambridge"],
    "University of Toronto": ["toronto", "uoft", "vector institute"],
}

NON_US_INSTITUTION_MARKERS: Tuple[str, ...] = (
    "shanghai jiao tong",
    "tsinghua",
    "peking university",
    "zhejiang university",
    "fudan university",
    "nanjing university",
    "science and technology of china",
    "chinese academy of sciences",
    "hong kong",
    "singapore",
    "nanyang technological",
    "eth zurich",
    "epfl",
    "oxford",
    "cambridge",
    "university college london",
    "imperial college",
    "edinburgh",
    "toronto",
    "waterloo",
    "british columbia",
    "mcgill",
    "montréal",
    "montreal",
    "kaist",
    "seoul national",
    "tokyo",
    "kyoto",
    "mbzuai",
    "max planck",
    "tu munich",
    "inria",
    "sorbonne",
    "melbourne",
    "sydney",
    "australian national",
    "china",
    "beijing",
    "shanghai",
    "shenzhen",
    "zurich",
    "lausanne",
)

STOP_WORDS: Set[str] = {
    "university",
    "of",
    "the",
    "at",
    "in",
    "institute",
    "technology",
    "college",
    "and",
    "for",
    "school",
    "department",
    "regents",
    "trustees",
    "board",
    "state",
    "campus",
}


def normalize_institution(raw: str) -> str:
    cleaned = re.sub(r"\s+", " ", (raw or "").strip())
    key = cleaned.lower().rstrip(".")
    if key in INSTITUTION_ALIASES:
        return INSTITUTION_ALIASES[key]
    return cleaned


def is_likely_non_us_institution(inst_norm: str) -> bool:
    low = (inst_norm or "").lower()
    if any(m in low for m in NON_US_INSTITUTION_MARKERS):
        return True
    # Any CJK character in institution name indicates non-US
    if re.search(r"[\u4e00-\u9fff]", inst_norm or ""):
        return True
    return False


def get_institution_match_keywords(inst_input: str, inst_norm: str) -> List[str]:
    """Return lowercase keywords (English + Chinese + abbreviations) identifying the institution in web text."""
    kws: List[str] = []
    if inst_norm in INSTITUTION_KEYWORDS:
        kws.extend(INSTITUTION_KEYWORDS[inst_norm])
    if inst_input and len(inst_input.strip()) >= 2:
        kws.append(inst_input.strip().lower())
    if inst_norm and len(inst_norm.strip()) >= 3:
        kws.append(inst_norm.strip().lower())
    # Deduplicate while preserving order
    seen = set()
    out: List[str] = []
    for k in kws:
        if k not in seen:
            seen.add(k)
            out.append(k)
    return out


def text_mentions_institution(text: str, inst_input: str, inst_norm: str) -> bool:
    low = (text or "").lower()
    kws = get_institution_match_keywords(inst_input, inst_norm)
    for kw in kws:
        if re.search(r"[\u4e00-\u9fff]", kw):
            if kw in low:
                return True
        elif len(kw) <= 4:
            if re.search(rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])", low):
                return True
        else:
            if kw in low:
                return True
    return False


def tokenize_significant(text: str) -> Set[str]:
    tokens = re.findall(r"[a-z0-9]+", (text or "").lower())
    return {t for t in tokens if len(t) >= 2 and t not in STOP_WORDS}


def institution_similarity(inst_a: str, inst_b: str) -> float:
    """Return [0.0, 1.0] similarity between two institution strings."""
    if not inst_a or not inst_b:
        return 0.0
    na = normalize_institution(inst_a).lower()
    nb = normalize_institution(inst_b).lower()
    if na == nb:
        return 1.0
    if na in nb or nb in na:
        return 0.9
    ta = tokenize_significant(na)
    tb = tokenize_significant(nb)
    if not ta or not tb:
        return 0.0
    overlap = len(ta & tb)
    if overlap == 0:
        return 0.0
    return overlap / min(len(ta), len(tb))


def split_person_name(name: str) -> Tuple[str, str]:
    parts = [p for p in re.split(r"\s+", name.strip()) if p]
    if not parts:
        return "", ""
    if len(parts) == 1:
        return parts[0], parts[0]
    return parts[0], parts[-1]


def person_name_matches(query_name: str, candidate_name: str) -> bool:
    """Check if two author names likely refer to the same person."""
    q_clean = re.sub(r"[^a-z\s]", " ", query_name.lower()).split()
    c_clean = re.sub(r"[^a-z\s]", " ", candidate_name.lower()).split()
    if not q_clean or not c_clean:
        return False
    # Last name must match
    if q_clean[-1] != c_clean[-1]:
        return False
    # First name exact or initial match
    q_first, c_first = q_clean[0], c_clean[0]
    if q_first == c_first:
        return True
    if (len(q_first) == 1 or len(c_first) == 1) and q_first[0] == c_first[0]:
        return True
    return False
