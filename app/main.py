import os
import re
import secrets
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import BackgroundTasks, FastAPI, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from markupsafe import Markup, escape
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

HERE = Path(__file__).parent
env = HERE.parent / ".env"
if env.exists():  # 의존성 없이 .env 로드
    for line in env.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())

from . import crawl, db, fmt, mail  # noqa: E402
from .match import _flex, _strip, analyze, norm_company  # noqa: E402

RANK = {"확정": 0, "가능": 1, "미확인": 2}

PASSWORD = os.environ.get("APP_PASSWORD", "")
PUBLIC = os.environ.get("HTTPS_ONLY") == "1"  # 인터넷에 공개(Tailscale Funnel)하는 배포
if PUBLIC and not PASSWORD:
    raise RuntimeError("공개 배포(HTTPS_ONLY=1)에서는 APP_PASSWORD가 반드시 필요합니다")
lock = threading.Lock()
FAILS = []  # 최근 로그인 실패 시각 (무차별 대입 방어: 10분에 8회 실패하면 10분간 잠금)
STATE = {"cur": "", "i": 0}  # 크롤링 진행 표시용


def run_all():
    """전 사이트 크롤링 -> 저장 -> 새 공고 중 조건 통과분 메일. 사이트 하나가 실패해도 계속."""
    if not lock.acquire(blocking=False):
        return
    try:
        now, known, c = time.time(), db.known_ids(), crawl.client()
        new, errors = set(), []
        for i, (name, fn) in enumerate(crawl.ADAPTERS.items(), 1):
            STATE.update(cur=name, i=i)
            try:
                jobs = fn(c, known)
                new |= set(db.save(jobs, now))
                db.log_run(name, len(jobs))
            except Exception as e:  # noqa: BLE001
                db.log_run(name, 0, f"{type(e).__name__}: {e}"[:300])
                errors.append(f"{name}: {type(e).__name__}: {e}"[:200])
        STATE.update(cur="", i=0)
        conf = db.get_conf()
        if errors and conf["email_on"] and conf["email"]:
            try:
                mail.alert(conf["email"], "[JobSearch] 크롤링 실패 알림", "\n".join(errors))
            except Exception:  # noqa: BLE001
                pass
        if conf["email_on"] and conf["email"] and new:
            hits = [j for j in judged() if j["id"] in new and j["mil"] != "미확인"]  # 메일은 병특 확정·가능만
            if hits:
                try:
                    mail.send(conf["email"], f"[JobSearch] 새 공고 {len(hits)}건", hits,
                              os.environ.get("BASE_URL", ""))
                except Exception as e:  # noqa: BLE001
                    db.log_run("mail", 0, f"{type(e).__name__}: {e}"[:300])
    finally:
        lock.release()


def hl(text, terms):
    """HTML 이스케이프 후 병특 문구를 <mark>로 강조."""
    t = str(escape(text or ""))
    pat = "|".join(_flex(x) for x in terms)
    return Markup(re.sub(f"({pat})", r"<mark>\1</mark>", t)) if pat else Markup(t)


def judged(mark_view=False):
    """DB 공고에 현재 설정을 적용(설정을 바꾸면 즉시 반영). 통과·비숨김만 반환, 사이트 간 중복 제거."""
    conf, jobs, marks = db.get_conf(), db.recent_jobs(), db.marks()
    known = {norm_company(j["company"]) for j in jobs if j["source"] == "mma"}
    best = {}
    for j in jobs:
        a = analyze(j, conf, known)
        if not a["ok"] or marks.get(j["id"]) == "hide":
            continue
        j = {**j, **a, "mark": marks.get(j["id"], ""), "ckey": norm_company(j["company"]) or j["id"]}
        key = (j["ckey"], _strip(j["title"]))
        if key not in best or RANK[j["mil"]] < RANK[best[key]["mil"]]:
            best[key] = j
    out = list(best.values())
    for j in out:
        j["ev_html"] = hl(j["ev"], conf["military_terms"]) if j["ev"] else ""
    return out


@asynccontextmanager
async def lifespan(app):
    sch = BackgroundScheduler(timezone="Asia/Seoul")
    sch.add_job(run_all, "cron", hour=12, minute=0, misfire_grace_time=3600)
    sch.start()
    yield
    sch.shutdown()


app = FastAPI(lifespan=lifespan)
app.add_middleware(SessionMiddleware, secret_key=os.environ.get("SECRET_KEY") or secrets.token_hex(16),
                   max_age=60 * 60 * 24 * 30, https_only=PUBLIC, same_site="lax")


@app.middleware("http")
async def no_index(request, call_next):
    resp = await call_next(request)
    resp.headers["X-Robots-Tag"] = "noindex, nofollow"   # 검색엔진 색인 방지
    resp.headers["Referrer-Policy"] = "same-origin"
    return resp
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
T = Jinja2Templates(directory=HERE / "templates")
T.env.filters["datetimeformat"] = lambda t: time.strftime("%m/%d %H:%M", time.localtime(t))


def authed(r: Request):
    return not PASSWORD or r.session.get("ok") is True  # 비밀번호 미설정이면 로그인 없이 허용


def page(r, name, **ctx):
    return T.TemplateResponse(r, name, ctx)


@app.get("/login")
def login_form(r: Request):
    return page(r, "login.html") if PASSWORD else RedirectResponse("/", 303)


@app.post("/login")
def login(r: Request, password: str = Form("")):
    now = time.time()
    FAILS[:] = [t for t in FAILS if now - t < 600]
    if len(FAILS) >= 8:
        return T.TemplateResponse(r, "login.html", {"err": "시도가 너무 많아요. 10분 뒤에 다시 해 주세요"}, status_code=429)
    if PASSWORD and secrets.compare_digest(password.encode(), PASSWORD.encode()):
        r.session["ok"] = True
        return RedirectResponse("/", 303)
    FAILS.append(now)
    time.sleep(1)  # 실패 시 지연
    return page(r, "login.html", err="비밀번호가 맞지 않아요")


@app.get("/")
def index(r: Request):
    """필터·정렬은 화면(JS)에서 처리 — 새로고침 없이 즉시 반영."""
    if not authed(r):
        return RedirectResponse("/login", 303)
    return page(r, "index.html", jobs=judged(), fresh=time.time() - 86400,
                running=lock.locked(), state=STATE, total_sources=len(crawl.ADAPTERS))


@app.get("/job/{job_id:path}")
def job_page(r: Request, job_id: str):
    """공고 상세: 본문을 보기 좋게 꾸며 보여주고, 원문 사이트로 이동하는 버튼을 둔다."""
    if not authed(r):
        return RedirectResponse("/login", 303)
    j = db.get_job(job_id)
    if not j:
        raise HTTPException(404, "공고를 찾을 수 없어요")
    conf = db.get_conf()
    a = analyze(j, conf, {norm_company(c) for c in db.mma_companies()})
    return page(r, "job.html", j=j, a=a, mark=db.marks().get(job_id, ""),
                body=fmt.render(j["body"], conf["military_terms"]))


@app.post("/mark")
def mark(r: Request, id: str = Form(""), m: str = Form("")):
    if authed(r):
        db.set_mark(id, m)
    return {"ok": True}


@app.post("/crawl")
def crawl_now(r: Request, bg: BackgroundTasks):
    if authed(r):
        bg.add_task(run_all)
    return RedirectResponse("/runs", 303)


@app.get("/runs")
def runs(r: Request):
    if not authed(r):
        return RedirectResponse("/login", 303)
    return page(r, "runs.html", runs=db.runs(), running=lock.locked(), state=STATE,
                total_sources=len(crawl.ADAPTERS))


LISTS = ("job_keywords", "exclude_keywords", "military_terms", "allowed_locations")


@app.get("/settings")
def settings(r: Request, saved: int = 0, mailed: str = ""):
    if not authed(r):
        return RedirectResponse("/login", 303)
    return page(r, "settings.html", c=db.get_conf(), saved=saved, mailed=mailed)


@app.post("/settings")
async def settings_save(r: Request):
    if not authed(r):
        return RedirectResponse("/login", 303)
    f = await r.form()
    conf = {k: [x.strip() for x in str(f.get(k, "")).splitlines() if x.strip()] for k in LISTS}
    conf |= {"email": str(f.get("email", "")).strip(),
             "email_on": "email_on" in f,
             "include_unknown_military": "include_unknown_military" in f,
             "include_unknown_location": "include_unknown_location" in f,
             "allowed_kind": str(f.get("allowed_kind", "all"))}
    db.set_conf(conf)
    return RedirectResponse("/settings?saved=1", 303)


@app.post("/testmail")
def testmail(r: Request):
    if not authed(r):
        return RedirectResponse("/login", 303)
    conf = db.get_conf()
    try:
        mail.send(conf["email"], "[JobSearch] 테스트 메일", [j for j in judged() if j["mil"] != "미확인"][:5], os.environ.get("BASE_URL", ""))
        msg = "ok"
    except Exception as e:  # noqa: BLE001
        msg = f"{type(e).__name__}: {e}"
    return RedirectResponse(f"/settings?mailed={quote(msg)}", 303)
