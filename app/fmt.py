"""공고 본문(줄바꿈 텍스트) -> 읽기 좋은 HTML. 마크다운처럼 제목·목록·문단·링크를 자동으로 꾸미고 병특 문구를 강조."""
import re

from markupsafe import Markup, escape

from .match import _flex

# 소제목으로 인식할 문구 (공백 제거 후 비교)
SECTION = {k.replace(" ", "") for k in [
    "주요업무", "담당업무", "하는 일", "업무내용", "직무내용", "직무소개", "포지션 소개", "모집부문", "모집분야", "모집요강", "모집직무", "모집 부문 / 상세내용",
    "자격요건", "지원자격", "필수요건", "필수 자격", "자격 조건", "우대사항", "우대조건", "우대 요건", "우대",
    "복리후생", "복지", "혜택 및 복지", "혜택", "복지혜택", "근무조건", "근무환경", "근무형태", "근무시간 및 형태", "근무지", "급여조건", "급여",
    "채용절차", "전형절차", "채용 프로세스", "접수방법", "지원방법", "제출서류", "접수기간",
    "회사소개", "기업소개", "서비스 소개", "회사 소개", "사용 기술", "기술스택", "자격면허", "상세내용", "상세 내용",
    "유의사항", "기타사항", "참고사항", "병역특례", "병역사항", "문의",
]}
BULLET = re.compile(r"^\s*(?:[•·∙●○◦▪▫■□◆◇▶▷►✓✔▸▹]\s*|[*\-–—]\s+|\d{1,2}[.)]\s+|[①-⑩]\s*|\(\d{1,2}\)\s*)")
URL = re.compile(r"(https?://[^\s<]+?)(?=[.,)\]]*(?:\s|<|$))")


def heading(line):
    """소제목이면 제목 글자, 아니면 None. 【제목】 [제목] ■ 제목 제목: 형태를 모두 인식."""
    t = line.strip()
    m = re.fullmatch(r"[【\[]\s*(.{1,24}?)\s*[】\]]", t)
    core = (m.group(1) if m else BULLET.sub("", t)).strip(" :：·-")
    if m or core.replace(" ", "") in SECTION:
        return core or None
    return None


def render(text, terms=()):
    pat = re.compile("(" + "|".join(_flex(t) for t in terms) + ")") if terms else None

    def inline(s):
        h = URL.sub(r'<a href="\1" target="_blank" rel="noopener">\1</a>', str(escape(s)))
        if pat:  # 태그 밖의 글자에서만 병특 문구 강조
            h = "".join(p if p.startswith("<") else pat.sub(r"<mark>\1</mark>", p) for p in re.split(r"(<[^>]+>)", h))
        return h

    out, in_ul = [], False

    def close():
        nonlocal in_ul
        if in_ul:
            out.append("</ul>")
            in_ul = False

    lines = []
    for raw in (text or "").split("\n"):  # 한 줄에 '• 항목 • 항목'이 이어진 경우 항목별로 나눈다
        lines += [f"• {x}" for x in re.split(r"\s*•\s*", raw) if x.strip()] if raw.count("•") >= 2 else [raw]
    for raw in lines:
        line = raw.strip()
        if not line:
            close()
        elif (h := heading(line)):
            close()
            out.append(f"<h3>{inline(h)}</h3>")
        elif line.startswith("※"):
            close()
            out.append(f'<p class="note">{inline(line)}</p>')
        elif (m := BULLET.match(line)) and line[m.end():].strip():
            if not in_ul:
                out.append("<ul>")
                in_ul = True
            out.append(f"<li>{inline(line[m.end():])}</li>")
        else:
            close()
            out.append(f"<p>{inline(line)}</p>")
    close()
    return Markup("".join(out))
