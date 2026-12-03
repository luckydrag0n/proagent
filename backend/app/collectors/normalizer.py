from __future__ import annotations

import re
from typing import Dict, List, Set, Tuple


INSTITUTION_ALIASES: Dict[str, str] = {
    # --- United States (Top Research Universities & Common Abbreviations) ---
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
    "ucsc": "University of California, Santa Cruz",
    "ucr": "University of California, Riverside",
    "uiuc": "University of Illinois Urbana-Champaign",
    "u of i": "University of Illinois Urbana-Champaign",
    "uic": "University of Illinois Chicago",
    "uw": "University of Washington",
    "uwash": "University of Washington",
    "ut austin": "University of Texas at Austin",
    "utaustin": "University of Texas at Austin",
    "utd": "University of Texas at Dallas",
    "tamu": "Texas A&M University",
    "texas a&m": "Texas A&M University",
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
    "dartmouth": "Dartmouth College",
    "duke": "Duke University",
    "jhu": "Johns Hopkins University",
    "johns hopkins": "Johns Hopkins University",
    "usc": "University of Southern California",
    "umd": "University of Maryland, College Park",
    "unc": "University of North Carolina at Chapel Hill",
    "ncsu": "North Carolina State University",
    "uw madison": "University of Wisconsin-Madison",
    "uw-madison": "University of Wisconsin-Madison",
    "wisc": "University of Wisconsin-Madison",
    "purdue": "Purdue University",
    "rice": "Rice University",
    "northwestern": "Northwestern University",
    "nwu": "Northwestern University",
    "bu": "Boston University",
    "neu": "Northeastern University",
    "northeastern": "Northeastern University",
    "umass": "University of Massachusetts Amherst",
    "umass amherst": "University of Massachusetts Amherst",
    "osu": "Ohio State University",
    "psu": "Pennsylvania State University",
    "penn state": "Pennsylvania State University",
    "uva": "University of Virginia",
    "vt": "Virginia Tech",
    "virginia tech": "Virginia Tech",
    "umn": "University of Minnesota",
    "wustl": "Washington University in St. Louis",
    "washu": "Washington University in St. Louis",
    "vanderbilt": "Vanderbilt University",
    "emory": "Emory University",
    "notre dame": "University of Notre Dame",
    "nd": "University of Notre Dame",
    "stony brook": "Stony Brook University",
    "sbu": "Stony Brook University",
    "rutgers": "Rutgers University",
    "asu": "Arizona State University",
    "uf": "University of Florida",
    "ucf": "University of Central Florida",
    "cu boulder": "University of Colorado Boulder",
    "utah": "University of Utah",
    "rochester": "University of Rochester",
    "uor": "University of Rochester",
    "pitt": "University of Pittsburgh",
    "upitt": "University of Pittsburgh",
    "cwru": "Case Western Reserve University",
    "msu": "Michigan State University",
    "iu": "Indiana University Bloomington",
    "rpi": "Rensselaer Polytechnic Institute",
    "tufts": "Tufts University",
    "georgetown": "Georgetown University",
    "gwu": "George Washington University",
    "umiami": "University of Miami",
    "ttic": "Toyota Technological Institute at Chicago",
    "allenai": "Allen Institute for AI",
    "ai2": "Allen Institute for AI",

    # --- Europe & UK ---
    "eth": "ETH Zurich",
    "eth zurich": "ETH Zurich",
    "ethz": "ETH Zurich",
    "epfl": "EPFL",
    "oxf": "University of Oxford",
    "oxford": "University of Oxford",
    "牛津": "University of Oxford",
    "牛津大学": "University of Oxford",
    "cambridge": "University of Cambridge",
    "剑桥": "University of Cambridge",
    "剑桥大学": "University of Cambridge",
    "ucl": "University College London",
    "imperial": "Imperial College London",
    "ic": "Imperial College London",
    "帝国理工": "Imperial College London",
    "edinburgh": "University of Edinburgh",
    "uoe": "University of Edinburgh",
    "爱丁堡": "University of Edinburgh",
    "爱丁堡大学": "University of Edinburgh",
    "manchester": "University of Manchester",
    "uom": "University of Manchester",
    "kcl": "King's College London",
    "warwick": "University of Warwick",
    "bristol": "University of Bristol",
    "tum": "Technical University of Munich",
    "tu munich": "Technical University of Munich",
    "lmu": "Ludwig-Maximilians-Universität München",
    "rwth": "RWTH Aachen University",
    "mpi": "Max Planck Institute",
    "max planck": "Max Planck Institute",
    "tu delft": "Delft University of Technology",
    "delft": "Delft University of Technology",
    "uva amsterdam": "University of Amsterdam",
    "inria": "Inria",
    "sorbonne": "Sorbonne University",
    "ku leuven": "KU Leuven",
    "kth": "KTH Royal Institute of Technology",
    "aalto": "Aalto University",
    "tubingen": "University of Tübingen",
    "tuebingen": "University of Tübingen",

    # --- Canada & Australia ---
    "uoft": "University of Toronto",
    "toronto": "University of Toronto",
    "多伦多大学": "University of Toronto",
    "waterloo": "University of Waterloo",
    "uwaterloo": "University of Waterloo",
    "滑铁卢大学": "University of Waterloo",
    "ubc": "University of British Columbia",
    "mcgill": "McGill University",
    "mila": "Université de Montréal",
    "udem": "Université de Montréal",
    "ualberta": "University of Alberta",
    "sfu": "Simon Fraser University",
    "anu": "Australian National University",
    "澳国立": "Australian National University",
    "unsw": "University of New South Wales",
    "usyd": "University of Sydney",
    "悉尼大学": "University of Sydney",
    "unimelb": "University of Melbourne",
    "melbourne": "University of Melbourne",
    "墨尔本大学": "University of Melbourne",
    "monash": "Monash University",
    "uq": "University of Queensland",

    # --- Singapore, Hong Kong, Macau & Taiwan ---
    "nus": "National University of Singapore",
    "新加坡国立": "National University of Singapore",
    "新加坡国立大学": "National University of Singapore",
    "ntu": "Nanyang Technological University",
    "南洋理工": "Nanyang Technological University",
    "南洋理工大学": "Nanyang Technological University",
    "smu": "Singapore Management University",
    "sutd": "Singapore University of Technology and Design",
    "hkust": "Hong Kong University of Science and Technology",
    "港科大": "Hong Kong University of Science and Technology",
    "香港科技大学": "Hong Kong University of Science and Technology",
    "hkust-gz": "Hong Kong University of Science and Technology (Guangzhou)",
    "hkust(gz)": "Hong Kong University of Science and Technology (Guangzhou)",
    "港科广": "Hong Kong University of Science and Technology (Guangzhou)",
    "hku": "University of Hong Kong",
    "港大": "University of Hong Kong",
    "香港大学": "University of Hong Kong",
    "cuhk": "Chinese University of Hong Kong",
    "港中文": "Chinese University of Hong Kong",
    "香港中文大学": "Chinese University of Hong Kong",
    "cuhk-sz": "Chinese University of Hong Kong, Shenzhen",
    "cuhksz": "Chinese University of Hong Kong, Shenzhen",
    "港中深": "Chinese University of Hong Kong, Shenzhen",
    "polyu": "Hong Kong Polytechnic University",
    "hkpolyu": "Hong Kong Polytechnic University",
    "港理工": "Hong Kong Polytechnic University",
    "cityu": "City University of Hong Kong",
    "港城大": "City University of Hong Kong",
    "hkbu": "Hong Kong Baptist University",
    "ntu taiwan": "National Taiwan University",

    # --- Mainland China ---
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
    "fdu": "Fudan University",
    "复旦大学": "Fudan University",
    "复旦": "Fudan University",
    "ustc": "University of Science and Technology of China",
    "中科大": "University of Science and Technology of China",
    "中国科学技术大学": "University of Science and Technology of China",
    "nju": "Nanjing University",
    "南京大学": "Nanjing University",
    "南大": "Nanjing University",
    "ruc": "Renmin University of China",
    "人大": "Renmin University of China",
    "中国人民大学": "Renmin University of China",
    "buaa": "Beihang University",
    "beihang": "Beihang University",
    "北航": "Beihang University",
    "北京航空航天大学": "Beihang University",
    "hit": "Harbin Institute of Technology",
    "哈工大": "Harbin Institute of Technology",
    "哈尔滨工业大学": "Harbin Institute of Technology",
    "hust": "Huazhong University of Science and Technology",
    "华科": "Huazhong University of Science and Technology",
    "华中科技大学": "Huazhong University of Science and Technology",
    "sysu": "Sun Yat-sen University",
    "中大": "Sun Yat-sen University",
    "中山大学": "Sun Yat-sen University",
    "whu": "Wuhan University",
    "武大": "Wuhan University",
    "武汉大学": "Wuhan University",
    "xjtu": "Xi'an Jiaotong University",
    "西交": "Xi'an Jiaotong University",
    "西安交通大学": "Xi'an Jiaotong University",
    "tongji": "Tongji University",
    "同济": "Tongji University",
    "同济大学": "Tongji University",
    "nku": "Nankai University",
    "南开大学": "Nankai University",
    "tju": "Tianjin University",
    "天津大学": "Tianjin University",
    "seu": "Southeast University",
    "东南大学": "Southeast University",
    "bnu": "Beijing Normal University",
    "北师大": "Beijing Normal University",
    "bit": "Beijing Institute of Technology",
    "北理工": "Beijing Institute of Technology",
    "bupt": "Beijing University of Posts and Telecommunications",
    "北邮": "Beijing University of Posts and Telecommunications",
    "westlake": "Westlake University",
    "西湖大学": "Westlake University",
    "shanghaitech": "ShanghaiTech University",
    "上科大": "ShanghaiTech University",
    "上海科技大学": "ShanghaiTech University",
    "sustech": "Southern University of Science and Technology",
    "南科大": "Southern University of Science and Technology",
    "南方科技大学": "Southern University of Science and Technology",
    "cas": "Chinese Academy of Sciences",
    "ucas": "University of Chinese Academy of Sciences",
    "中科院": "Chinese Academy of Sciences",
    "国科大": "University of Chinese Academy of Sciences",
    "shanghai ai lab": "Shanghai AI Laboratory",
    "baai": "Beijing Academy of Artificial Intelligence",
    "智源": "Beijing Academy of Artificial Intelligence",

    # --- Japan, Korea & Middle East ---
    "kaist": "Korea Advanced Institute of Science and Technology",
    "snu": "Seoul National University",
    "postech": "Pohang University of Science and Technology",
    "yonsei": "Yonsei University",
    "utokyo": "University of Tokyo",
    "东大": "University of Tokyo",
    "东京大学": "University of Tokyo",
    "kyoto": "Kyoto University",
    "mbzuai": "Mohamed bin Zayed University of Artificial Intelligence",
    "kaust": "King Abdullah University of Science and Technology",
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
    "Renmin University of China": ["renmin", "ruc", "人民大学", "人大"],
    "Beihang University": ["beihang", "buaa", "北航"],
    "Harbin Institute of Technology": ["harbin institute", "hit.edu", "哈工大"],
    "Huazhong University of Science and Technology": ["huazhong", "hust", "华中科技", "华科"],
    "Sun Yat-sen University": ["sun yat-sen", "sysu", "中山大学"],
    "Westlake University": ["westlake", "西湖大学"],
    "ShanghaiTech University": ["shanghaitech", "上科大", "上海科技大学"],
    "Southern University of Science and Technology": ["sustech", "南科大", "南方科技大学"],
    "Chinese Academy of Sciences": ["chinese academy of sciences", "cas.cn", "ucas", "中科院"],
    "National University of Singapore": ["nus", "national university of singapore", "新加坡国立"],
    "Nanyang Technological University": ["ntu", "nanyang technological", "南洋理工"],
    "Hong Kong University of Science and Technology": ["hkust", "港科大", "香港科技"],
    "University of Hong Kong": ["hku", "university of hong kong", "港大", "香港大学"],
    "Chinese University of Hong Kong": ["cuhk", "港中文", "香港中文"],
    "Hong Kong Polytechnic University": ["polyu", "港理工", "香港理工"],
    "City University of Hong Kong": ["cityu", "港城大", "香港城市大学"],
    "Carnegie Mellon University": ["cmu", "carnegie mellon"],
    "Massachusetts Institute of Technology": ["mit", "massachusetts institute of technology", "csail"],
    "Stanford University": ["stanford"],
    "University of California, Berkeley": ["berkeley", "ucb", "bair", "eecs.berkeley"],
    "ETH Zurich": ["eth zurich", "ethz"],
    "EPFL": ["epfl"],
    "University of Oxford": ["oxford", "牛津"],
    "University of Cambridge": ["cambridge", "剑桥"],
    "University of Edinburgh": ["edinburgh", "爱丁堡"],
    "University of Toronto": ["toronto", "uoft", "vector institute"],
    "University of Waterloo": ["waterloo", "uwaterloo"],
}

NON_US_INSTITUTION_MARKERS: Tuple[str, ...] = (
    "shanghai jiao tong",
    "tsinghua",
    "peking university",
    "zhejiang university",
    "fudan university",
    "nanjing university",
    "renmin university",
    "beihang",
    "harbin institute",
    "huazhong university",
    "sun yat-sen",
    "wuhan university",
    "xi'an jiaotong",
    "tongji university",
    "nankai",
    "tianjin university",
    "southeast university",
    "beijing normal",
    "beijing institute of technology",
    "beijing university of posts",
    "westlake university",
    "shanghaitech",
    "southern university of science and technology",
    "science and technology of china",
    "chinese academy of sciences",
    "shanghai ai laboratory",
    "beijing academy of artificial intelligence",
    "hong kong",
    "singapore",
    "nanyang technological",
    "national taiwan",
    "eth zurich",
    "epfl",
    "oxford",
    "cambridge",
    "university college london",
    "imperial college",
    "edinburgh",
    "manchester",
    "king's college london",
    "warwick",
    "bristol",
    "toronto",
    "waterloo",
    "british columbia",
    "mcgill",
    "montréal",
    "montreal",
    "alberta",
    "simon fraser",
    "kaist",
    "seoul national",
    "pohang",
    "yonsei",
    "tokyo",
    "kyoto",
    "mbzuai",
    "king abdullah",
    "max planck",
    "tu munich",
    "technical university of munich",
    "ludwig-maximilians",
    "rwth aachen",
    "delft",
    "amsterdam",
    "inria",
    "sorbonne",
    "ku leuven",
    "kth royal",
    "aalto",
    "tübingen",
    "melbourne",
    "sydney",
    "new south wales",
    "monash",
    "queensland",
    "australian national",
    "china",
    "beijing",
    "shanghai",
    "shenzhen",
    "guangzhou",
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


def is_unexpanded_abbreviation(raw: str, normalized: str) -> bool:
    """Return True if the input looks like a short/CJK abbreviation not found in INSTITUTION_ALIASES."""
    r = (raw or "").strip()
    if not r or r.lower() != (normalized or "").strip().lower():
        return False
    if re.search(r"[\u4e00-\u9fff]", r):
        return True
    if len(r) <= 6 and " " not in r:
        return True
    return False


def is_likely_non_us_institution(inst_norm: str) -> bool:
    low = (inst_norm or "").lower()
    if any(m in low for m in NON_US_INSTITUTION_MARKERS):
        return True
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
    if q_clean[-1] != c_clean[-1]:
        return False
    q_first, c_first = q_clean[0], c_clean[0]
    if q_first == c_first:
        return True
    if (len(q_first) == 1 or len(c_first) == 1) and q_first[0] == c_first[0]:
        return True
    return False
