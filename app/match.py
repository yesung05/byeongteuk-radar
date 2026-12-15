"""공고 판정: 병역특례 문구 / 근무지 / 경력 / 직무 키워드. 설정(conf)은 웹에서 수정 가능."""
import re
from functools import lru_cache

# 컴퓨터·IT 직무 키워드 (놓치는 공고가 없도록 넓게). 영문은 단어 경계로 매칭(AI가 Retail에 걸리지 않음).
# '엔지니어'·'개발'처럼 기계/제조에도 쓰이는 애매한 단어는 일부러 뺐다.
IT_KEYWORDS = [
    # 개발 일반
    "개발자", "프로그래머", "프로그래밍", "소프트웨어", "SW", "S/W", "Developer", "Programmer", "Software",
    "웹개발", "앱개발", "웹 개발", "앱 개발", "웹", "어플리케이션", "애플리케이션", "Application",
    "백엔드", "프론트엔드", "프론트", "풀스택", "Backend", "Back-end", "Frontend", "Front-end", "Fullstack", "Full-stack",
    "퍼블리셔", "퍼블리싱", "HTML", "CSS", "UI", "모바일", "Android", "안드로이드", "iOS", "게임", "Unity", "Unreal", "유니티", "언리얼",
    # 인프라·보안·시스템
    "서버", "클라우드", "Cloud", "인프라", "Infra", "DevOps", "MLOps", "SRE", "DBA", "데이터베이스", "DB", "SQL",
    "정보보안", "정보 보안", "보안관제", "보안 엔지니어", "사이버보안", "모의해킹", "Security", "네트워크", "Network", "시스템 엔지니어", "시스템엔지니어", "시스템 개발", "시스템 운영",
    "전산", "IT", "정보처리", "정보시스템", "컴퓨터공학", "컴퓨터 공학", "컴퓨터과학", "컴퓨터 과학", "SI", "SM", "QA", "테스터", "테스트 엔지니어", "Linux", "리눅스",
    # 임베디드·로봇
    "임베디드", "Embedded", "펌웨어", "Firmware", "F/W", "FPGA", "IoT", "로보틱스", "ROS", "자율주행", "블록체인",
    # 데이터·AI
    "데이터", "Data", "빅데이터", "AI", "A.I", "인공지능", "머신러닝", "딥러닝", "Machine Learning", "Deep Learning", "ML",
    "LLM", "NLP", "자연어", "컴퓨터비전", "Computer Vision", "생성형", "GPT", "RAG", "추천 시스템", "알고리즘", "Algorithm",
    "통계", "분석가", "Analytics", "BI", "ETL",
    # 언어·프레임워크·도구
    "Python", "파이썬", "Java", "JavaScript", "TypeScript", "Kotlin", "Swift", "C++", "C#", "Golang", "PHP", "Ruby", "Rust", "Scala",
    "React", "Vue", "Angular", "Spring", "Django", "Flask", "FastAPI", "Node", "Node.js", "Next.js", ".NET", "Flutter",
    "Docker", "Kubernetes", "AWS", "Azure", "GCP", "TensorFlow", "PyTorch", "Spark", "Hadoop", "Kafka", "Tableau", "PowerBI",
]

DEFAULT_CONF = {
    "job_keywords": IT_KEYWORDS,
    "body_min_hits": 3,                 # 제목·태그에 없어도 본문에 서로 다른 키워드가 이만큼 나오면 포함
    "exclude_keywords": [],             # 제목에 있으면 숨김 (놓침 방지를 위해 기본은 비움. 경력은 별도 필터가 거름)
    "military_terms": ["병특", "병역특례", "산업기능요원", "산기요", "산업기능", "병역지정업체",
                       "병역대체복무", "병역혜택", "전문연구요원"],
    "allowed_locations": ["서울", "부천", "광명", "안양", "시흥", "구리", "하남", "남양주", "성남", "광주시"],
    "include_unknown_military": True,   # 병특 문구 없는 공고도 보여줄지(미확인 배지)
    "include_unknown_location": True,   # 근무지 불명/재택 공고 포함
    "allowed_kind": "all",              # all | 보충역 | 현역 (명시된 요원 형태가 다르면 제외)
    "email": "",
    "email_on": True,
}

# 병특 문구 근처(±15자)에 이게 있으면 '불가'로 본다
NEG = re.compile(r"불가|없음|없습니다|미지원|미채용|안함|않|제외|아닙니다|어렵|해당없")
# '산기'는 단독어일 때만 (산기원, 산기술 같은 오탐 방지)
SANGI = re.compile(r"(?<![가-힣A-Za-z])산기(?![가-힣A-Za-z])")


def _strip(s):
    return re.sub(r"[\s\-_·.,()\[\]/]", "", s or "").lower()


def norm_company(name):
    n = re.sub(r"\(주\)|㈜|주식회사|\(유\)|유한회사", "", name or "")
    return _strip(n)


def military(text, terms, company="", known=frozenset()):
    """-> '확정' | '가능' | '불가' | '미확인'"""
    if norm_company(company) in known:
        return "확정"
    t = _strip(text)
    spans = [(m.start(), m.end()) for term in terms for m in re.finditer(re.escape(_strip(term)), t)]
    # 단독 '산기': 원문 기준으로 찾고 그 주변을 따로 검사
    sangi = [m.span() for m in SANGI.finditer(text or "")]
    hits = [NEG.search(t[max(0, a - 15):b + 15]) is None for a, b in spans]
    hits += [NEG.search((text or "")[max(0, a - 15):b + 15]) is None for a, b in sangi]
    if not hits:
        return "미확인"
    return "가능" if any(hits) else "불가"


def location(loc, allowed):
    """-> '허용' | '제외' | '미확인'"""
    loc = loc or ""
    if not loc.strip() or re.search(r"재택|전국|원격|무관", loc):
        return "미확인"
    return "허용" if any(a in loc for a in allowed) else "제외"


def career_ok(career):
    return bool(re.search(r"신입|무관", career or ""))


# 본문 판정에는 일반 단어(AI·통계·소프트웨어·데이터 등: 사이트 메뉴/회사 소개에도 흔함)를 세지 않고,
# 실제 개발 공고에만 나오는 기술 용어만 센다.
BODY_TERMS = {k.lower() for k in [
    "Python", "파이썬", "Java", "JavaScript", "TypeScript", "Kotlin", "Swift", "C++", "C#", "Golang", "PHP", "Ruby", "Rust", "Scala",
    "React", "Vue", "Angular", "Spring", "Django", "Flask", "FastAPI", "Node", "Node.js", "Next.js", ".NET", "Flutter",
    "Docker", "Kubernetes", "AWS", "Azure", "GCP", "Linux", "리눅스", "SQL", "DB", "HTML", "CSS", "TensorFlow", "PyTorch",
    "Spark", "Hadoop", "Kafka", "개발자", "프로그래머", "프로그래밍", "백엔드", "프론트엔드", "Backend", "Frontend", "DevOps", "MLOps",
    "머신러닝", "딥러닝", "Machine Learning", "Deep Learning", "LLM", "NLP", "알고리즘", "임베디드", "펌웨어", "Embedded", "Firmware",
]}


@lru_cache(maxsize=8)
def _kw_re(kws):
    """영문 키워드는 단어 경계(앞뒤가 영문·숫자가 아님), 한글 키워드는 부분 일치."""
    pats = {}
    for k in kws:
        e = re.escape(k)
        pats[k.lower()] = rf"(?<![A-Za-z0-9]){e}(?![A-Za-z0-9])" if k.isascii() else e
    return {k: re.compile(p, re.I) for k, p in pats.items()}


def keyword_hits(text, kws):
    return {k for k, r in _kw_re(tuple(kws)).items() if r.search(text or "")}


def keyword_ok(job, conf):
    """제목·태그에 키워드가 있으면 통과, 없으면 본문에 서로 다른 키워드가 body_min_hits개 이상일 때 통과."""
    title = job.get("title", "")
    if any(k.lower() in title.lower() for k in conf["exclude_keywords"]):
        return False
    kws = conf["job_keywords"]
    if keyword_hits(f"{title} {job.get('tags','')}", kws):
        return True
    body = keyword_hits((job.get("body") or "")[:4000], [k for k in kws if k.lower() in BODY_TERMS])
    return len(body) >= conf.get("body_min_hits", 3)


def _flex(term):
    """'병역특례' -> 글자 사이 공백을 허용하는 정규식"""
    return r"\s*".join(re.escape(ch) for ch in term if not ch.isspace())


def evidence(text, terms, width=50):
    """병특 문구가 처음 나온 위치 주변 문장 (판정 근거 표시용). 없으면 ''."""
    text = text or ""
    pats = [_flex(t) for t in terms] + [SANGI.pattern]
    ms = [m for p in pats for m in re.finditer(p, text)]
    if not ms:
        return ""
    m = min(ms, key=lambda m: m.start())
    return " ".join(text[max(0, m.start() - width):m.end() + width].split())   # 줄바꿈 정리


def kind(job, ev=""):
    """요원 형태: '보충역' | '현역' | '현역·보충역' | '' (제목/태그/근거 문장에서만 판단)"""
    t = f"{job.get('title','')} {job.get('tags','')} {ev}"
    h, b = "현역" in t, "보충역" in t
    return "현역·보충역" if h and b else "현역" if h else "보충역" if b else ""


TYPE_JEON = re.compile(r"전문\s*연구\s*요원|전문연")
TYPE_SANGI = re.compile(r"산업\s*기능|산기요|(?<![가-힣A-Za-z])산기(?![가-힣A-Za-z])")
GENERIC = re.compile(r"병특|병역\s*특례|병역\s*지정|병역\s*대체|병역\s*혜택")
EMPLOY = re.compile(r"고용형태\s+(산업기능요원|전문연구요원|승선근무예비역)")   # 병역일터의 구조화된 항목
# 병역일터 모든 공고에 들어 있는 안내문/제목 문구: 종류 판정과 근거 문장에서 제외한다
BOILER = re.compile(r"※\s*배정인원이란[^\n]*|산업기능요원 병역지정업체 채용공고|병역지정업체정보")


def clean_body(body):
    return BOILER.sub("", body or "")


def _explicit(t):
    return (["산기요"] if TYPE_SANGI.search(t) else []) + (["전문연"] if TYPE_JEON.search(t) else [])


def service_types(job, mil=""):
    """병역특례 종류 ['산기요'] / ['전문연'] / 둘 다.
    우선순위: ① 병역일터 '고용형태' 항목 ② 제목·태그에 명시 ③ 본문에 명시 ④ '병특'만 있으면 산기요로 추정."""
    raw, body = job.get("body") or "", clean_body(job.get("body"))
    m = EMPLOY.search(re.sub(r"\s+", " ", raw))
    if job.get("source") == "mma" and m:
        return {"산업기능요원": ["산기요"], "전문연구요원": ["전문연"]}.get(m.group(1), [])
    for t in (f"{job.get('title','')} {job.get('tags','')}", body):
        if (ty := _explicit(t)):
            return ty
    return ["산기요"] if GENERIC.search(f"{job.get('title','')} {body}") or mil == "확정" else []


def analyze(job, conf, known=frozenset()):
    """공고 dict -> dict(ok, mil, loc, kind, ev, types). 설정을 바꾸면 바로 반영된다."""
    text = f"{job.get('title','')} {clean_body(job.get('body'))}"
    mil = military(text, conf["military_terms"], job.get("company", ""), known)
    loc = location(job.get("location", ""), conf["allowed_locations"])
    ev = evidence(text, conf["military_terms"])
    k = kind(job, ev)
    ck = conf.get("allowed_kind", "all")
    ok = career_ok(job.get("career")) and keyword_ok(job, conf)
    ok = ok and mil != "불가" and loc != "제외"
    ok = ok and (mil != "미확인" or conf["include_unknown_military"])
    ok = ok and (loc != "미확인" or conf["include_unknown_location"])
    ok = ok and (ck == "all" or not k or ck in k)
    return dict(ok=ok, mil=mil, loc=loc, kind=k, ev=ev, types=service_types(job, mil))


def judge(job, conf, known=frozenset()):
    """공고 dict -> (표시할지, 병역판정, 근무지판정)"""
    a = analyze(job, conf, known)
    return a["ok"], a["mil"], a["loc"]
