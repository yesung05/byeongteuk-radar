"""사이트 어댑터. 각 fetch(client, known) -> [job dict]. known = 이미 DB에 있는 'source:id' (상세 재요청 방지).
job: source,id,company,title,url,career,location,body,tags,deadline
사이트 구조가 바뀌면 해당 함수만 고치면 된다. 검색 쿼리는 병특 문구 변형으로 후보를 모은다."""
import random
import re
import time
from urllib.parse import quote

import httpx
from selectolax.lexbor import LexborHTMLParser as P

UA = "Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
QUERIES = ["산업기능요원", "병역특례", "병특", "전문연구요원"]


def client():
    return httpx.Client(headers={"User-Agent": UA}, follow_redirects=True, timeout=30)


def get(c, url, **kw):
    time.sleep(random.uniform(0.6, 1.5))  # 차단 방지 딜레이
    r = c.request(kw.pop("method", "GET"), url, **kw)
    r.raise_for_status()
    return r


BLOCK = re.compile(r"(</(?:p|div|li|tr|h[1-6]|ul|ol|table|dl|dt|dd|section|article|caption)>|<br\s*/?>)", re.I)


def text(html, sel=""):
    """HTML -> 줄바꿈이 살아있는 본문. 소스의 들여쓰기 개행은 버리고 블록 태그 끝에서만 줄을 바꾼다."""
    html = re.sub(r"\s+", " ", html or "")
    html = re.sub(r"<li[^>]*>", "• ", BLOCK.sub(r"\1\n", html), flags=re.I)
    h = P(html)
    for t in h.css("script,style,noscript"):
        t.decompose()
    root = (h.css_first(sel) if sel else None) or h
    lines = (re.sub(r"[ \t\u00a0\u3000]+", " ", ln).strip() for ln in root.text().split("\n"))
    out = re.sub(r"(?:•\s*){2,}", "", "\n".join(lines))          # 빈 목록 기호 제거
    out = re.sub(r"^•\s*$", "", out, flags=re.M)
    return re.sub(r"\n{3,}", "\n\n", out).strip()


def sections(d, fields):
    """JSON 본문 필드들을 '【제목】 내용' 형태로 이어 붙인다."""
    return "\n\n".join(f"【{label}】\n{d[k].strip()}" for k, label in fields if d.get(k) and str(d[k]).strip())


def job(source, id, **kw):
    base = dict(source=source, id=f"{source}:{id}", company="", title="", url="", career="",
                location="", body="", tags="", deadline="")
    return base | kw


# ---------- 사람인 ----------
def saramin(c, known):
    out, seen = [], set()
    for q in QUERIES:
        for page in (1, 2):
            r = get(c, f"https://www.saramin.co.kr/zf_user/search/recruit?searchword={quote(q)}"
                       f"&recruitPage={page}&recruitPageCount=40")
            for it in P(r.text).css("div.item_recruit"):
                rid = it.attributes.get("value")
                if not rid or rid in seen:
                    continue
                seen.add(rid)
                a = it.css_first(".job_tit a")
                cond = [s.text(strip=True) for s in it.css(".job_condition span")]
                j = job("saramin", rid, title=a.attributes.get("title", "") if a else "",
                        company=(it.css_first(".corp_name a") or it.css_first(".corp_name")).text(strip=True),
                        url=f"https://www.saramin.co.kr/zf_user/jobs/relay/view?rec_idx={rid}",
                        location=cond[0] if cond else "", career=cond[1] if len(cond) > 1 else "",
                        deadline=(it.css_first(".job_date") or P("<i></i>").css_first("i")).text(strip=True),
                        tags=(it.css_first(".job_sector").text(strip=True) if it.css_first(".job_sector") else ""))
                if j["id"] not in known:
                    j["body"] = text(get(c, f"https://www.saramin.co.kr/zf_user/jobs/relay/view-detail?rec_idx={rid}").text)
                out.append(j)
    return out


# ---------- 잡코리아 ----------
def jobkorea(c, known):
    out, seen = [], set()
    for q in QUERIES[:2] + QUERIES[3:]:
        for page in (1, 2):
            # careerType=1: 신입 # ponytail: 신입만 조회, 경력무관 공고는 놓칠 수 있음
            r = get(c, f"https://www.jobkorea.co.kr/Search/?stext={quote(q)}&careerType=1&Page_No={page}")
            for gid in dict.fromkeys(re.findall(r"/Recruit/GI_Read/(\d+)", r.text)):
                if gid in seen:
                    continue
                seen.add(gid)
                j = job("jobkorea", gid, url=f"https://www.jobkorea.co.kr/Recruit/GI_Read/{gid}", career="신입")
                if j["id"] not in known:
                    try:
                        d = get(c, j["url"]).text
                    except httpx.HTTPStatusError:  # 삭제/이동된 공고는 건너뜀
                        continue
                    t =(P(d).css_first("title").text() or "")
                    m = re.match(r"(.+?) 채용 - (.+?) \| 잡코리아", t)
                    j["company"], j["title"] = (m.group(1), m.group(2)) if m else ("", t)
                    a = re.search(r'\\"address\\":\\"([^\\]+)', d)
                    j["location"] = a.group(1) if a else ""
                    # 본문은 iframe srcDoc 속성 안에 있음
                    j["body"] = text(d) + "\n" + "\n".join(text(f.attributes.get("srcdoc") or "") for f in P(d).css("iframe"))
                out.append(j)
    return out


# ---------- 인크루트 (euc-kr) ----------
def incruit(c, known):
    out, seen = [], set()
    for q in QUERIES:
        r = get(c, f"https://search.incruit.com/list/search.asp?col=job&kw={quote(q, encoding='euc-kr')}")
        h = P(r.content.decode("cp949", "ignore"))
        for ul in h.css("ul.c_row[jobno]"):
            jid = ul.attributes["jobno"]
            a = ul.css_first(".cl_top a[href*=jobpost]")
            if jid in seen or not a:
                continue
            seen.add(jid)
            md = [s.text(strip=True) for s in ul.css(".cl_md span")]
            j = job("incruit", jid, title=a.text(strip=True), company=ul.css_first(".cpname").text(strip=True),
                    url=f"https://job.incruit.com/jobdb_info/jobpost.asp?job={jid}",
                    location=md[0] if md else "", career=md[1] if len(md) > 1 else "")
            if j["id"] not in known:
                raw = get(c, j["url"]).content.decode("cp949", "ignore")
                h = P(raw)
                box = h.css_first("#incruit_contents")
                head = text(box.html if box else raw).split("게시중단 요청")[0].split("인쇄하기", 1)[-1].strip()
                fr = h.css_first("#ifrmJobCont")  # 상세 본문은 iframe 안
                extra = text(get(c, fr.attributes["src"]).content.decode("cp949", "ignore")) if fr else ""
                j["body"] = (head + "\n\n" + extra).strip()
            out.append(j)
    return out


# ---------- 원티드 (공개 JSON, 키워드 검색 없음 → 신입 개발 최신순 + 본문 검사) ----------
def wanted(c, known):
    out = []
    for off in (0, 100):
        r = get(c, "https://www.wanted.co.kr/api/v4/jobs", params={
            "country": "kr", "job_sort": "job.latest_order", "years": 0, "tag_type_ids": 518,
            "locations": ["seoul.all", "gyeonggi.all"], "limit": 100, "offset": off})
        for d in r.json()["data"]:
            lo, hi = d.get("annual_from"), d.get("annual_to")
            j = job("wanted", d["id"], title=d["position"], company=d["company"]["name"],
                    url=f"https://www.wanted.co.kr/wd/{d['id']}",
                    location=(d.get("address") or {}).get("full_location", ""),
                    career="신입" if not lo else f"경력 {lo}~{hi}년")
            if j["id"] not in known:
                dt = get(c, f"https://www.wanted.co.kr/api/v4/jobs/{d['id']}").json()["job"]["detail"]
                j["body"] = sections(dt, [("intro", "회사 소개"), ("main_tasks", "주요 업무"), ("requirements", "자격 요건"),
                                          ("preferred_points", "우대 사항"), ("benefits", "혜택 및 복지")])
            out.append(j)
    return out


# ---------- 점핏 (공개 JSON, career=0 신입) ----------
def jumpit(c, known):
    out = []
    for page in (1, 2, 3, 4):
        r = get(c, f"https://jumpit-api.saramin.co.kr/api/positions?sort=reg_dt&career=0&page={page}")
        for d in r.json()["result"]["positions"]:
            j = job("jumpit", d["id"], title=d["title"], company=d["companyName"],
                    url=f"https://jumpit.saramin.co.kr/position/{d['id']}", career="신입",
                    location=" ".join(d.get("locations") or []), tags=" ".join(d.get("techStacks") or []),
                    deadline=(d.get("closedAt") or "")[:10])
            if j["id"] not in known:
                x = get(c, f"https://jumpit-api.saramin.co.kr/api/position/{d['id']}").json()["result"]
                j["location"] = x.get("location") or j["location"]
                j["body"] = sections(x, [("serviceInfo", "회사 소개"), ("responsibility", "주요 업무"),
                                         ("qualifications", "자격 요건"), ("preferredRequirements", "우대 사항"),
                                         ("welfares", "복지"), ("recruitProcess", "채용 절차")])
            out.append(j)
    return out


# ---------- 병역일터 (병역지정업체 채용공고: 전부 병특) ----------
def mma(c, known):
    base = "https://work.mma.go.kr/caisBYIS/search/cygonggogeomsaek.do"
    c.get(base + "?menu_id=m_m7_1")  # 세션 쿠키 확보
    out = []
    for page in (1, 2):
        r = get(c, base, method="POST", data={"menu_id": "m_m7_1", "pageUnit": "50", "pageIndex": str(page)})
        for a in P(r.text).css("td.title a[href*=cygonggo_no]"):
            href = a.attributes["href"].replace("&amp;", "&")
            no = re.search(r"cygonggo_no=(\d+)", href).group(1)
            j = job("mma", no, title=a.text(strip=True),
                    url="https://work.mma.go.kr" + href)
            if j["id"] not in known:
                t = text(get(c, j["url"]).text, "#content")
                flat = re.sub(r"\s+", " ", t)
                g = lambda p: (re.search(p, flat) or [None, ""])[1].strip()
                j["company"] = g(r"업체명 (.+?) 업종")
                j["location"] = g(r"주소 (.+?) 홈페이지")
                j["career"] = g(r"자격요원 (\S+)")
                j["deadline"] = g(r"접수기간 (\S+)")
                j["tags"] = f'요원형태 {g(r"요원형태 (\S+)")} 고용형태 {g(r"고용형태 (\S+)")}'
                j["body"] = t
            out.append(j)
    return out


# mma를 먼저 돌려야 같은 회사의 다른 사이트 공고를 '확정'으로 판정할 수 있다
ADAPTERS = {"mma": mma, "saramin": saramin, "jobkorea": jobkorea, "incruit": incruit,
            "wanted": wanted, "jumpit": jumpit}
