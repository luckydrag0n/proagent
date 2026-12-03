from __future__ import annotations

import re
from typing import Dict, Set, Tuple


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
    "pku": "Peking University",
    "sjtu": "Shanghai Jiao Tong University",
    "zju": "Zhejiang University",
    "kaist": "Korea Advanced Institute of Science and Technology",
    "utokyo": "University of Tokyo",
    "mbzuai": "Mohamed bin Zayed University of Artificial Intelligence",
}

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
