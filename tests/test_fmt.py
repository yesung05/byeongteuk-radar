import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from app.fmt import render, heading

T = ["병특", "병역특례", "산업기능요원"]


def test_headings_and_lists():
    h = str(render("【주요 업무】\n• 서버 개발\n• API 설계\n\n자격요건\n- Python 경험\n1. 학력 무관", T))
    assert h.count("<h3>") == 2 and "<h3>주요 업무</h3>" in h
    assert h.count("<ul>") == 2 and h.count("<li>") == 4 and "<li>서버 개발</li>" in h


def test_heading_variants():
    for s in ["[우대사항]", "■ 복리후생", "주요업무 :", "【채용절차】"]:
        assert heading(s), s
    assert heading("서버를 개발하고 운영합니다") is None


def test_links_marks_and_escape():
    h = str(render("지원: https://a.com/x?y=1&z=2). 병역 특례 가능 <script>", T))
    assert '<a href="https://a.com/x?y=1&amp;z=2"' in h
    assert "<mark>병역 특례</mark>" in h
    assert "<script>" not in h and "&lt;script&gt;" in h
    assert 'href="https://a.com/x?y=1&amp;z=2)' not in h          # 끝의 ')' 는 링크에서 제외


def test_note():
    assert '<p class="note">※ 유의' in str(render("※ 유의사항입니다", T))


def test_mail_links():
    from app.mail import build
    j = dict(id="saramin:1", title="AI <개발자>", company="A", location="서울", career="신입", source="saramin",
             mil="가능", kind="보충역", ev="병특 가능", url="https://ext.example/1?a=1&b=2")
    plain, html = build([j], "http://100.1.2.3:8000/")
    assert 'href="http://100.1.2.3:8000/job/saramin%3A1"' in html          # 제목 -> 앱 상세 페이지
    assert 'href="https://ext.example/1?a=1&amp;b=2"' in html               # 원문 링크도 항상 표시
    assert "http://100.1.2.3:8000/job/saramin%3A1" in plain and "https://ext.example/1?a=1&b=2" in plain
    assert "&lt;개발자&gt;" in html and "http://100.1.2.3:8000/\">전체 목록 보기" in html
    plain2, html2 = build([j], "")                                          # BASE_URL 없으면 깨진 링크 대신 원문으로
    assert 'href=""' not in html2 and "정리된 본문" not in html2


def test_inline_bullets_split():
    h = str(render("• 가능 • 나 • 다", T))
    assert h.count("<li>") == 3 and "<li>나</li>" in h
