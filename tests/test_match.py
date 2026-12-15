import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from app.match import military, location, judge, DEFAULT_CONF as C

T = C["military_terms"]


def test_military_variants():
    for s in ["병특 가능", "병역 특례 지원", "산업기능요원 근무 가능", "산업 기능 요원", "산기요 채용", "산기 가능", "[병역특례] 모집"]:
        assert military(s, T) == "가능", s


def test_military_negative_and_false_positive():
    assert military("병역특례 불가", T) == "불가"
    assert military("산업기능요원 채용하지 않습니다", T) == "불가"
    assert military("산기원 출신 우대", T) == "미확인"
    assert military("군필자 우대", T) == "미확인"


def test_military_body_and_known():
    assert military("제목 " + "x" * 500 + " 본문 끝에 병특 가능합니다", T) == "가능"
    assert military("", T, "(주)네이버랩스", {"네이버랩스"}) == "확정"


def test_location():
    a = C["allowed_locations"]
    assert location("서울 구로구", a) == "허용"
    assert location("경기 구리시", a) == "허용"
    assert location("광주광역시", a) == "제외"
    assert location("부산 해운대구", a) == "제외"
    assert location("재택근무", a) == "미확인"


def test_judge():
    job = dict(title="AI 개발자 (신입)", career="신입", location="서울 강남구", body="병특 가능", company="x")
    assert judge(job, C)[0]
    assert not judge({**job, "location": "부산"}, C)[0]
    assert not judge({**job, "career": "경력 5년"}, C)[0]
    assert not judge({**job, "body": "병특 불가"}, C)[0]


def test_evidence_kind_analyze():
    from app.match import evidence, kind, analyze
    ev = evidence("우대사항: 병역 특례 가능, 성실하신 분", T)
    assert "병역 특례" in ev
    assert kind({"title": "[보충역] 백엔드", "tags": ""}) == "보충역"
    job = dict(title="AI 개발자", career="신입", location="서울", body="산업기능요원(보충역) 가능", company="x", tags="")
    assert analyze(job, C)["kind"] == "보충역"
    assert not analyze(job, {**C, "allowed_kind": "현역"})["ok"]
    assert analyze(job, {**C, "allowed_kind": "보충역"})["ok"]


def test_service_types():
    from app.match import service_types as st
    j = lambda title="", body="", **kw: {"title": title, "body": body, **kw}
    assert st(j("산업기능요원 가능")) == ["산기요"]
    assert st(j("전문연구요원 근무 가능")) == ["전문연"]
    assert st(j("산기요, 전문연 모두 가능")) == ["산기요", "전문연"]
    assert st(j("병역특례 가능")) == ["산기요"]                       # 종류 미명시 -> 산기요 추정
    assert st(j("복지 좋음")) == []
    # 제목에 명시된 종류가 본문의 일반 문구보다 우선
    assert st(j("[전문연구요원] AI 연구원", "산업기능요원 우대")) == ["전문연"]


def test_service_types_mma():
    from app.match import service_types as st, analyze, DEFAULT_CONF
    boiler = "※ 배정인원이란: 산업기능요원 등으로 편입할 수 있는 인원(T/O)"      # 병역일터 모든 공고에 들어 있는 안내문
    jeon = {"source": "mma", "title": "AI 연구원 채용", "tags": "요원형태 기타 고용형태 전문연구요원",
            "body": f"산업기능요원 병역지정업체 채용공고\n요원형태 기타 고용형태 전문연구요원\n{boiler}"}
    sangi = {**jeon, "title": "생산직 채용", "body": f"요원형태 보충역 고용형태 산업기능요원\n{boiler}"}
    assert st(jeon) == ["전문연"] and st(sangi) == ["산기요"]
    assert "배정인원" not in analyze({**jeon, "career": "신입", "company": "x", "location": "서울"}, DEFAULT_CONF)["ev"]


def test_mma_evidence_clean():
    from app.match import analyze, DEFAULT_CONF
    body = "채용공고 X\n병역지정업체정보\n병역지정업체정보\n업체명 A\n요원형태 보충역 고용형태 산업기능요원\n급여 3000"
    ev = analyze({"source": "mma", "title": "백엔드 개발자", "career": "신입", "company": "A", "location": "서울", "body": body, "tags": ""},
                 DEFAULT_CONF)["ev"]
    assert "고용형태 산업기능요원" in ev and "\n" not in ev and "병역지정업체정보" not in ev
