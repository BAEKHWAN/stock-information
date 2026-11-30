# nasdaq-f — 나스닥100 선물 아침 차트 (BH 투자 연구소)

매일 아침 7:10(한국시간)에 전날 나스닥100 선물(NQ=F) 1분봉을 받아
한국시간 15:30(KRX 정규장 마감)·20:00(NXT 마감) 대비 등락을 보여 주는 사이트와 텔레그램 알림.

## 지켜야 할 규칙

- ⓪ **모든 말은 한국어로** 한다. (진행 상황, 질문, 정리, 요약 칸 모두)
- ① **이 폴더(`C:\workspace\stock-information\nasdaq-f`)와 저장소 공통 파일**(`C:\workspace\stock-information` 맨 위의 `.git`·`.github`·`.gitignore`·`README.md`)에서만 작업한다. 그 밖의 폴더(다른 프로젝트 폴더 포함)는 만들거나 고치지 않는다. (2026-12-01 BH 결정)
- ② 파이썬 패키지는 **Python 3.12 `.venv`에만** 설치하고(`py -3.12 -m venv .venv`), 설치한 것은 `requirements.txt`에 기록한다.
- ③ BH가 정할 일(종목, 디자인, 기준 시각, 알림 문구 등)은 **먼저 묻는다.**
- ④ 비밀 값(텔레그램 봇 토큰·채팅 ID 등)은 **`.env` 한 곳**에만 둔다. BH가 메모장으로 열어 값만 붙여 넣는다.
  값은 대화창·코드·로그에 절대 출력하지 않고, **들어갔는지만** 확인한다. GitHub Actions에서는 저장소 Secrets를 쓴다.
- ⑤ BH는 개발이 처음인 투자자다. 쉬운 말로, 눌러야 할 버튼은 그때그때 어디를 누르는지 알려 준다.
- ⑥ 일이 끝나면 **✔ 된 것 / ✘ 안 된 것(이유) / 📂 열어 볼 파일** 순서로 정리한다.
- ⑦ 화면 디자인: 상승 빨강·하락 파랑, 카드 위·옆 색 띠(border-top/left 강조선, `::before` 색 줄) 금지, 휴대폰 화면에서도 확인.
- ⑧ 바꾸고 싶어질 값(기준 시각, 종목 코드 `NQ=F`, 이름, 사이트 주소, 색 등)은 **`my-settings.json` 한 곳**에 둔다. 코드에 직접 박지 않는다.
- ⑨ 올리기 전에 비밀 키·개인 정보가 섞였는지 검사한다 (`.githooks/pre-commit` → `scripts/check_secrets.py`).
- ⑩ GitHub는 비공개 저장소 **`BAEKHWAN/stock-information` 안의 `nasdaq-f/` 폴더**, Vercel은 프로젝트 **`nasdaq-f`**(Root Directory `nasdaq-f`). 다른 주식 정보 프로젝트는 같은 저장소의 새 폴더로 만든다. (2026-12-01 BH 결정)

## 구조

| 파일 | 하는 일 |
|---|---|
| `my-settings.json` | 바꿀 만한 값 모음 (종목, 기준 시각, 이름, 색, 사이트 주소) |
| `scripts/nqf.py` | 거래일 판단(서머타임·주말·휴장), 1분봉 받기, 기준가·등락 계산 |
| `scripts/make_report.py` | 실행 입구: 데이터 → `data/latest.json` → `index.html` → `chart.png` |
| `scripts/render_png.py` | 텔레그램용 1분봉 차트 그림(matplotlib) |
| `scripts/send_telegram.py` | 텔레그램으로 요약 + 그림 전송 (`.env` 또는 Secrets 값 사용) |
| `scripts/check_secrets.py` | 커밋 전 비밀 값·개인 정보 검사 |
| `templates/index.template.html` | 사이트 화면 틀 (데이터가 여기에 끼워져 `index.html`이 됨) |
| `vendor/` | lightweight-charts (Apache-2.0, LICENSE 함께) |
| `../.github/workflows/nasdaq-f-morning.yml` | (저장소 맨 위) 매일 한국시간 07:10 자동 실행 (UTC 22:10, 일~목), `nasdaq-f` 폴더에서 실행 |
| `.githooks/pre-commit` | 저장소 전체 커밋 전 비밀 검사 (`core.hooksPath = nasdaq-f/.githooks`) |

## 자주 쓰는 명령

```powershell
.venv\Scripts\python scripts\make_report.py              # 가장 최근 끝난 거래일로 만들기
.venv\Scripts\python scripts\make_report.py --date 2026-11-27   # 특정 미국 거래일
.venv\Scripts\python scripts\send_telegram.py            # 텔레그램 보내기 (.env 필요)
```
