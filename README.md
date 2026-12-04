# Hacking워치

databrew WATCH 시리즈 — 대한민국 해킹·정보유출 사고 현황판. https://hacking.databrew.co.kr

## 구조
- `data/incidents.json` — 사고 DB(원본). 사고별 ID·날짜·피해(인원/건수/금액/중단시간, 변경 이력 보존)·공격 유형·당국 조치·출처·검증 상태. 공식 집계(`official_tallies`), 회사명 미공개 사고(`unnamed`)도 여기.
- `data/news.json` — 수집 기사(제목·언론사·시각·링크만). `data/candidates.json` — DB 갱신 검토 대기. `data/runlog.json` — 수집 로그.
- `pipeline/collect.py` 수집 → `link.py` 사고 연결·클러스터·전재 중복·후보 등록 → `build.py` 집계·`site/data`·CSV/JSON·RSS·sitemap.
- `site/` — 정적 화면(GitHub Pages). `admin/` — 로컬 관리자 도구. `tools/seed_incidents.py` — 2026-12-04 초기 소급 조사 기록.

## 자동 갱신
`.github/workflows/update.yml` — 한국시간 08·12·18·23시 수집 → 연결 → 빌드 → 수집 자료 커밋 → Pages 배포. 화면용 산출물(site/data, site/downloads, rss.xml, sitemap.xml)은 저장소에 두지 않고 매번 Actions에서 만든다. 푸시는 빌드·배포만.
사고 DB(incidents.json)는 자동으로 고치지 않는다. 새 사고·피해 규모 변화로 보이는 기사는 검토 대기에 올라간다.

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
