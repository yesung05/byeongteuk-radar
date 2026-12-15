import os
import smtplib
from email.message import EmailMessage
from html import escape
from urllib.parse import quote


def _deliver(to, subject, plain, html):
    user, pw = os.environ.get("SMTP_USER"), os.environ.get("SMTP_PASS")
    if not (user and pw):
        raise RuntimeError(".env에 SMTP_USER / SMTP_PASS(Gmail 앱 비밀번호)를 설정한 뒤 서버를 재시작하세요")
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = user, to, subject
    m.set_content(plain)
    m.add_alternative(html, subtype="html")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as s:
        s.login(user, pw)
        s.send_message(m)


def alert(to, subject, text):
    """크롤링 실패 등 간단한 알림."""
    _deliver(to, subject, text, f"<pre style=\"font:14px/1.5 -apple-system,sans-serif\">{escape(text)}</pre>")


LINK = "color:#0071e3;font-size:13px;text-decoration:none"


def build(jobs, base_url=""):
    """(plain, html) 생성. 제목은 앱 상세 페이지(BASE_URL 설정 시), 공고 원문 링크는 항상 표시."""
    base = base_url.rstrip("/")
    total, jobs = len(jobs), jobs[:30]  # 첫 실행처럼 건수가 많을 때 메일이 너무 길어지지 않게
    app = lambda j: f"{base}/job/{quote(j['id'], safe='')}" if base else j["url"]
    meta = lambda j: " · ".join(x for x in (j["company"], j["location"], j["career"], j["source"],
                                            f"병특 {j['mil']}", j["kind"]) if x)

    def row(j):
        links = [f'<a href="{escape(j["url"])}" style="{LINK}">공고 원문 ↗</a>']
        if base:
            links.append(f'<a href="{escape(app(j))}" style="{LINK}">정리된 본문 보기</a>')
        ev = f'<br><span style="color:#8a6d00;font-size:12px">“…{escape(j["ev"])}…”</span>' if j["ev"] else ""
        return (f'<p style="margin:0 0 18px"><a href="{escape(app(j))}" style="font-size:16px;font-weight:600;'
                f'color:#1d1d1f;text-decoration:none">{escape(j["title"])}</a><br>'
                f'<span style="color:#6e6e73;font-size:13px">{escape(meta(j))}</span>{ev}'
                f'<br>{" &nbsp;·&nbsp; ".join(links)}</p>')

    more = f"외 {total - len(jobs)}건 · " if total > len(jobs) else ""
    foot = (f'<p><a href="{escape(base)}/">{more}전체 목록 보기</a></p>' if base
            else f"<p>{more}전체 목록은 JobSearch에서 확인하세요.</p>" if more else "")
    html = ('<div style="font-family:-apple-system,\'Apple SD Gothic Neo\',sans-serif;max-width:560px">'
            f'<h2 style="font-weight:700">새 공고 {total}건</h2>{"".join(row(j) for j in jobs)}{foot}</div>')
    plain = f"새 공고 {total}건\n\n" + "\n\n".join(
        f"{j['title']}\n{meta(j)}\n원문: {j['url']}" + (f"\n본문: {app(j)}" if base else "") for j in jobs)
    return plain + (f"\n\n전체 목록: {base}/" if base else ""), html


def send(to, subject, jobs, base_url=""):
    """jobs: judged() 결과 dict 목록. Gmail 앱 비밀번호 사용 (.env: SMTP_USER, SMTP_PASS)."""
    _deliver(to, subject, *build(jobs, base_url))
