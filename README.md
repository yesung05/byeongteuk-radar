# 병특레이더 (JobSearch)

> 병역특례(산업기능요원·전문연구요원)가 가능한 **IT·컴퓨터 분야 채용공고**를 매일 모아서, 내 조건에 맞는 것만 보여주고 메일로 알려주는 개인용 웹앱. 라즈베리 파이 한 대에서 돌아갑니다.

## 무엇을 하나
- **6곳을 매일 낮 12시(KST)에 자동 수집** — 사람인 · 잡코리아 · 인크루트 · 원티드 · 점핏 · 병역일터
- **병역특례 판정** — 제목·본문을 모두 검사해 `확정` / `가능` / `미확인`으로 분류
  - 병특, 병역특례, 산업기능요원, 산기요, 전문연구요원 등 표기 변형을 인식하고, "병특 불가" 같은 부정 표현은 자동 제외
  - 병역일터에 올라온 업체와 회사명이 일치하면 `확정`
  - 산업기능요원 / 전문연구요원 종류, 보충역 / 현역 형태 구분
- **내 조건으로 필터** — 신입·경력무관, 컴퓨터 직무 키워드(영문은 단어 단위 매칭), 근무지(서울·인접 경기), 병특 종류. 전부 웹 설정 화면에서 수정
- **보기 편한 화면** — 같은 회사 공고는 붙여서 표시, 정렬·필터 즉시 반영, 공고 본문을 제목·목록 단위로 정리한 상세 페이지, 모바일 대응
- **메일 알림** — 새 공고 중 병특 확정·가능만 한 통으로 요약 (Gmail SMTP)

## 기술 스택
Python · FastAPI · SQLite · APScheduler · httpx + selectolax · Jinja2 (프론트 프레임워크 없이 순수 HTML/CSS/JS)

```
app/
  crawl.py     # 사이트별 어댑터 (사이트가 바뀌면 해당 함수만 수정)
  match.py     # 병특·근무지·경력·직무 판정 로직
  fmt.py       # 공고 본문 → 읽기 좋은 HTML
  main.py      # 웹 라우트, 스케줄러, 로그인
  mail.py  db.py  templates/  static/
tests/         # pytest
```

## 실행
```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                  # 값 채우기
uvicorn app.main:app --port 8000                      # http://127.0.0.1:8000
```
첫 크롤링은 화면의 **"지금 크롤링"** 버튼으로 시작할 수 있습니다 (약 10분).

### `.env`
| 키 | 설명 |
|---|---|
| `SMTP_USER`, `SMTP_PASS` | 메일 발송용 Gmail 주소와 [앱 비밀번호](https://myaccount.google.com/apppasswords) |
| `APP_PASSWORD` | 웹 로그인 비밀번호 (로컬에서만 쓸 때는 생략 가능) |
| `SECRET_KEY` | 세션 서명 키 (임의의 긴 문자열) |
| `HTTPS_ONLY` | `1`이면 공개 배포 모드 — 쿠키 HTTPS 전용, `APP_PASSWORD` 없으면 서버가 시작되지 않음 |
| `BASE_URL` | 메일 속 링크가 가리킬 주소 |

## 라즈베리 파이 배포 + 외부 접속 (앱 설치 없이)
1. 코드를 파이에 복사하고 `jobsearch.service`의 `User`/경로를 맞춘 뒤 `sudo systemctl enable --now jobsearch`
   (앱은 `127.0.0.1:8000`에서만 열립니다)
2. [Tailscale](https://tailscale.com/download) 설치 후 `sudo tailscale up`으로 계정 연결
3. `sudo tailscale funnel --bg 8000` → `https://<기기이름>.<tailnet>.ts.net` 공개 주소 생성
   (Tailscale 관리 콘솔에서 HTTPS와 Funnel 허용 필요). 접속하는 기기에는 앱이 필요 없습니다.
4. `.env`에 `APP_PASSWORD`, `HTTPS_ONLY=1`, `BASE_URL=<공개 주소>` 설정

공개 주소로 열 때는 **로그인 비밀번호가 필수**입니다. 로그인 반복 실패 시 10분간 잠기며, 검색엔진 색인은 차단됩니다.

## 한계와 주의
- 병역특례 판정은 공고 문구를 근거로 한 **보조 정보**입니다. 지원 자격(정보처리 분야의 자격·전공·경력 요건 등)과 최신 규정은 반드시 병무청/병역일터에서 확인하세요.
- 병역일터는 최근 공고 일부만 수집하며, 지정업체 전체 명단 대조는 아직 지원하지 않습니다.
- 사이트 구조가 바뀌면 해당 사이트의 수집이 실패할 수 있습니다 (실패는 "기록" 화면에 표시되고 메일로 알려줍니다).
- 각 사이트의 이용약관·robots.txt를 확인하고 **개인 용도로, 낮은 빈도**(사이트당 하루 1회, 요청 간 지연)로만 사용하세요.

## 테스트
```bash
pip install pytest && python -m pytest tests
```
