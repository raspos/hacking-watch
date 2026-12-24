# Hacking워치

databrew WATCH 시리즈 — 대한민국 금융권 해킹·정보유출 사고 현황판. https://hacking.databrew.co.kr

## 구조
- `data/incidents.json` — 사고 DB(원본). 사고별 ID·날짜·피해(인원/건수/금액/중단시간, 변경 이력 보존)·공격 유형·당국 조치·출처·검증 상태. 공식 집계(`official_tallies`), 회사명 미공개 사고(`unnamed`)도 여기.
- `data/news.json` — 수집 기사(제목·언론사·시각·링크만). `data/candidates.json` — DB 갱신 검토 대기. `data/runlog.json` — 수집 로그.
- `pipeline/collect.py` 수집 → `link.py` 사고 연결·클러스터·전재 중복·후보 등록 → `build.py` 집계·`site/data`·CSV/JSON·RSS·sitemap.
- `site/` — 정적 화면(GitHub Pages). `admin/` — 로컬 관리자 도구. `tools/seed_incidents.py` — 2026-12-04 초기 소급 조사 기록.

## 자동 갱신
`.github/workflows/update.yml` — 한국시간 08:17·12:17·18:17·23:17 수집 → 연결 → 빌드 → 수집 자료 커밋 → Pages 배포. 화면용 산출물(site/data, site/downloads, rss.xml, sitemap.xml)은 저장소에 두지 않고 매번 Actions에서 만든다. 푸시는 빌드·배포만.
정기 Google 뉴스 검색은 1회 최대 36개를 2초 간격으로 조회한다. 3일 매체 검색 9개와 7일 기업 후속 검색 27개를 순환한다. 매체 검색 16개는 정상 실행 2회에, 기업 101개는 4회에 한 바퀴 돈다. 실행 지연이나 제한으로 관측 공백이 생길 수 있다. 이전에 확인한 기사와 검토 기록은 유지한다.

HTTP 429·401·403 또는 Retry-After를 받거나 같은 원천의 요청이 연속 2회 실패하면 그 원천의 남은 요청을 중단한다. 다른 원천은 별도로 처리한다. 같은 실행 안에서는 재시도하지 않는다. 다음 예약도 최초 6시간, 반복 12시간, 이후 24시간과 서버가 지정한 시간 중 더 긴 대기 시간을 준수한다. 재개 후 정상 수집하면 해당 원천의 보류를 해제한다. 인증 오류는 운영자가 권한을 확인한다.

`data/runlog.json`의 `queries`는 계획한 Google 검색 수, `attempts`는 원천별 실제 시도 수, `holds`는 원천별 보류 사유와 재개 하한, `google_cursor`는 다음 순환 위치다. 보류 중에도 `errors`에 기록해 전체 성공으로 판정하지 않는다.

사고 DB(incidents.json)는 자동으로 고치지 않는다. 새 사고·피해 규모 변화로 보이는 기사는 검토 대기에 올라간다.

GitHub Actions는 예약 실행이 지연되거나 누락될 수 있어 정각을 피해서 예약한다([공식 안내](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)). 예약 시각은 실행 보장 시각이 아니다.
갱신이 멈추면 아래 목록에서 진행·대기 중인 실행이 없는지 먼저 확인한 뒤, 필요할 때 수동 수집을 한 번 실행한다.
```
gh run list --repo raspos/hacking-watch --workflow update.yml --limit 10
gh workflow run update.yml --repo raspos/hacking-watch --ref main -f collect=true
```
완료 후 원격 `data/runlog.json`의 최신 `finished`·`added`·`errors`, Actions의 Pages 배포 단계, 공개 `/data/dashboard.json`·`/data/news.json`의 `generated`를 확인한다. Actions 성공 여부와 수집 로그의 외부 요청 오류는 별도로 확인한다.

## 관리자
```
python -X utf8 admin/serve.py
```
출력되는 `http://127.0.0.1:8892/?token=…` 로 연다(로컬 전용·실행마다 새 토큰). 사고 등록·수정, 피해 규모 변경(이력 추가), 병합, 출처 추가, 검증 상태 변경, 검토 대기 처리, 수집·빌드·테스트 실행, 수집 로그, CSV/JSON 다운로드. 저장 후 `git pull --rebase`(자동 수집 커밋을 먼저 받기) → `git commit` → `push` 하면 배포된다.

## 로컬 확인
```
python -X utf8 -m unittest discover -s tests -q
python -X utf8 pipeline/link.py && python -X utf8 pipeline/build.py
python -m http.server 8891 --directory site
```
