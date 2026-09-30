# READMEv1 — 용접기 트러블슈팅 대응 시스템 복구 명세

작성일: 2026-09-17  
목적: **이 파일만 읽고도 현재 서비스를 동일하게 재구축**할 수 있게 한다.  
실제 증상/원인/조치 데이터·이미지 바이너리는 이 문서에 실을 수 없다. 데이터 복구는 **SQLite 백업 파일** 또는 **엑셀 원본 재임포트**로 한다.

공개 주소: `http://43.201.229.107:5005/`  
로컬: `http://127.0.0.1:5005/`  
포트: **5005** (host `0.0.0.0`)  
브랜드 색: `#88113C` (Hyundai PNS maroon)

---

## 0. 한 줄 요약

Flask + SQLite(WAL) + 단일 HTML SPA(`templates/app.html`) + 관리자 Jinja 페이지.  
고객은 로그인 없이 증상 검색·단계별 진단·공통점검·사용률·기기이상·용접결함·일상점검·과거 AS 이력을 본다.  
관리자(`admin`)만 데이터 CRUD, 그룹/탭, 엑셀 임포트, DB 백업/복원을 한다.

---

## 1. 전부 날아갔을 때 복구 순서

우선순위가 높은 것부터 살린다.

### 1-1. 폴더가 남아 있는 경우 (가장 빠름)

```
d:\Warehouse\wwwroot\pns trouble
```

1. Python 3.x 설치
2. `start.bat` 실행 또는:

```bat
cd /d "d:\Warehouse\wwwroot\pns trouble"
python -m pip install -r requirements.txt
python app.py
```

3. 브라우저에서 `http://127.0.0.1:5005/` 확인
4. Flask는 **직접 실행**한다. 에이전트/백그라운드로 켜지 말 것(운영 중 프로세스 충돌). `debug=False` 이므로 **Python 코드 변경 후 반드시 재시작**. HTML/CSS/JS는 `send_file`로 바로 반영.

### 1-2. 코드는 없고 DB 백업만 있는 경우

1. 이 문서대로 프로젝트를 다시 만든다.
2. `data/` 폴더를 만들고 백업 `.db`를 아래로 복사한다.

```
data/troubleshooting.db
```

3. 같은 폴더의 `-wal`, `-shm`은 복원 시 **삭제**한다 (`backup_job.restore_backup`과 동일).
4. `python app.py` → `boot()`가 스키마를 보강하고 관리자가 없으면 생성한다.

백업 파일 위치(현재 구현):

- 일일: `data/backups/daily/pns_as_daily_YYYYMMDD.db`
- 수동: `data/backups/manual/pns_as_manual_YYYYMMDD_HHMMSS.db`
- 업로드: `data/backups/manual/pns_as_upload_YYYYMMDD_HHMMSS.db`

관리자 화면 **DB 백업 → 복원** 버튼이 이 복원을 수행한다.

### 1-3. DB도 없고 엑셀만 있는 경우

`data/source/`에 아래 이름 패턴으로 엑셀을 둔다.

| 파일 패턴 | 용도 |
|---|---|
| `*카테고리*.xlsx` | 그룹/웹탭 |
| `*DB*.xlsx` | 트러블 레코드 + 일상점검 시트 |

빈 DB로 기동하면 `boot.import_sources_if_empty()`가 자동 임포트한다.  
또는 관리자 **엑셀 원본**에서 업로드한다.

엑셀 시트:

- `트러블DB` (2행부터): 아래 13열
- `일상점검` (있으면): 제목KO, 항목KO, 제목EN, 항목EN

`트러블DB` 열 순서 (0부터):

0. 기종(해당기종 문자열)
1. 분류 (`기종별 트러블` / `공통 기기이상` / `용접결함` / `과거 AS 이력(현장기록)` / `점검절차`)
2. 증상 KO
3. 원인 KO
4. 조치 KO
5. 그룹명(참고, 웹탭으로 group_id 못 찾으면 사용)
6. 공식 기술분류
7. 공식 전원타입
8. 행ID (`TRB-00001` 형식, 없으면 채번)
9. 웹탭ID (필수)
10. Symptom EN
11. Cause EN
12. Action EN

카테고리 엑셀: 5행부터 A=그룹명, B=웹탭ID, C=웹탭 한글명.  
영문 그룹/기종명은 `data/html_meta.json`과 매칭되면 그걸 쓴다.

### 1-4. 이미지도 날아간 경우

`static/img/`에 다음 파일을 다시 넣는다. 없으면 공통 점검 탭 그림만 깨진다.

- `block.png`, `block_en.png` — 종합결선/제어 블록도
- `pcb.jpg`, `pcb_en.png` — PCB 커넥터 위치
- `panel.jpg`, `panel_en.png` — 에러 로그 화면

### 1-5. 초기 계정 (DB에 users가 0건일 때만 자동 생성)

| 아이디 | 비밀번호 | 역할 |
|---|---|---|
| admin | admin | 관리자 |
| viewer | viewer | 조회(관리 화면 불가) |

비밀번호는 Werkzeug `generate_password_hash`. 운영 시 반드시 변경.

Flask secret: 환경변수 `PNS_TROUBLE_SECRET`, 없으면 `pns-trouble-secret-change-in-production`.

---

## 2. 실행 환경

- OS: Windows Server (현재 `win32`). 경로에 공백 있음: `pns trouble`
- Python 패키지 (`requirements.txt`):

```
flask>=3.0.0
werkzeug>=3.0.0
openpyxl>=3.1.0
```

- 업로드 최대 32MB
- SQLite: `PRAGMA journal_mode=WAL`, `foreign_keys=ON`, `busy_timeout=5000`
- 시간 문자열: `%Y-%m-%d %H:%M:%S` (로컬, 사실상 KST 서버)

`start.bat`: UTF-8 코드페이지, 의존성 설치 후 `python app.py`.

**금지 사항**

- `generate_frontend.py`를 함부로 실행하지 말 것. 원본 HTML로 `templates/app.html`을 덮어써서 이후 UI/성능 수정이 사라진다.
- Flask를 백그라운드로 중복 기동하지 말 것.
- `git commit`/`push`는 사용자 요청 없이 하지 말 것.

---

## 3. 디렉터리 구조 (복구 시 동일하게)

```
pns trouble/
  app.py                 Flask 엔트리, 라우트, gzip, app-data 캐시
  boot.py                스키마/관리자/엑셀 시드
  db.py                  경로, 커넥션, 스키마, 행ID, 감사로그
  app_data.py            공개 API용 JSON 조립
  backup_job.py          일일/수동 백업, 복원, 설정
  excel_io.py            엑셀 임포트/템플릿 내보내기
  workbooks.py           원본 xlsx 저장·미리보기
  generate_frontend.py   (구버전 생성기 — 운영 중 사용 금지)
  start.bat
  requirements.txt
  READMEv1.md            이 파일
  templates/
    app.html             공개 홈 (CSS+HTML+JS 한 파일)
    login.html
    admin_base.html      관리자 공통 CSS/레이아웃
    _admin_nav.html      홈 / 데이터관리 / 그룹탭 / 엑셀 / DB백업 / 로그아웃
    admin_records.html
    admin_groups.html
    admin_upload.html
    admin_backup.html
    admin_audit.html     라우트는 있으나 내비에서 제거됨
  static/
    js/admin.js          관리자 화면 JS (?v= 캐시버스트)
    img/                 공통점검 이미지 6종
    pns-index-preview.html  (현대 PNS 채용페이지 미리보기, 본 서비스 필수 아님)
  data/
    troubleshooting.db   운영 DB
    html_meta.json       그룹/기종 영문 메타
    model_tags.json      원인 행의 해당기종 태그 영문 맵
    source/              시드 엑셀, 구 프로토타입 HTML
    uploads/             trouble_db.xlsx, category.xlsx
    backups/
      settings.json
      daily/
      manual/
```

`/` 는 Jinja 렌더가 아니라 `send_file(templates/app.html)` 이다.

---

## 4. 데이터베이스 스키마 (그대로 재생성)

`db.init_schema()`:

```sql
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT NOT NULL UNIQUE COLLATE NOCASE,
  password_hash TEXT NOT NULL,
  display_name TEXT NOT NULL,
  role TEXT NOT NULL DEFAULT 'viewer',  -- admin | viewer
  active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS model_groups (
  group_id TEXT PRIMARY KEY,
  name_ko TEXT NOT NULL,
  name_en TEXT NOT NULL DEFAULT '',
  sort_order INTEGER NOT NULL DEFAULT 0,
  active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS web_tabs (
  web_tab_id TEXT PRIMARY KEY,
  group_id TEXT NOT NULL,
  name_ko TEXT NOT NULL,
  name_en TEXT NOT NULL DEFAULT '',
  sort_order INTEGER NOT NULL DEFAULT 0,
  active INTEGER NOT NULL DEFAULT 1,
  FOREIGN KEY (group_id) REFERENCES model_groups(group_id)
);

CREATE TABLE IF NOT EXISTS id_sequence (
  name TEXT PRIMARY KEY,
  last_value INTEGER NOT NULL
);
-- seed: INSERT OR IGNORE trouble_row = 0
-- 새 행ID: TRB-00001 형식, 삭제 후 재사용 안 함

CREATE TABLE IF NOT EXISTS trouble_records (
  row_id TEXT PRIMARY KEY,
  web_tab_id TEXT NOT NULL DEFAULT '',
  target_models TEXT NOT NULL DEFAULT '',
  category_type TEXT NOT NULL,
  symptom_ko TEXT NOT NULL DEFAULT '',
  cause_ko TEXT,
  action_ko TEXT,
  group_id TEXT NOT NULL DEFAULT '',
  official_tech_class TEXT,
  power_type TEXT,
  symptom_en TEXT,
  cause_en TEXT,
  action_en TEXT,
  is_new INTEGER NOT NULL DEFAULT 0,
  is_deleted INTEGER NOT NULL DEFAULT 0,  -- 소프트 삭제
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  created_by TEXT,
  updated_by TEXT
);

CREATE TABLE IF NOT EXISTS daily_checks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title_ko TEXT NOT NULL,
  title_en TEXT,
  item_ko TEXT NOT NULL,
  item_en TEXT,
  sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS i18n_dictionary (
  dict_key TEXT PRIMARY KEY, ko TEXT NOT NULL, en TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_logs (
  audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
  table_name TEXT NOT NULL,
  record_pk TEXT NOT NULL,
  action TEXT NOT NULL,
  actor TEXT NOT NULL,
  before_json TEXT,
  after_json TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS backup_logs (
  backup_id INTEGER PRIMARY KEY AUTOINCREMENT,
  file_path TEXT NOT NULL,
  created_at TEXT NOT NULL,
  note TEXT  -- JSON: {note, result, error, kind}
);

CREATE TABLE IF NOT EXISTS source_files (
  kind TEXT PRIMARY KEY,  -- trouble_db | category
  original_name TEXT NOT NULL,
  stored_path TEXT NOT NULL,
  size_bytes INTEGER NOT NULL DEFAULT 0,
  uploaded_at TEXT NOT NULL,
  uploaded_by TEXT
);
```

인덱스: `web_tab_id`, `category_type`, `symptom_ko`, `is_deleted`.

공통 탭 상수: `app_data.COMMON_TAB = "공통(전기종)"`.

`blank_unknown()`: 원인 값이 `원인미상/미기재/미상/n/a/unknown/-` 이면 공개 이력에서 빈 문자열.

---

## 5. 공개 JSON (`GET /api/app-data`)

`build_app_data()`가 DB를 프로토타입 `DATA` 형태로 만든다.

분류 분기:

- `공통 기기이상` → `common.machineIssues[]` `{symptom, cause, action, *_en, isNew}`
- `용접결함` → `common.weldDefects[]` 동일
- `과거 AS…` → `history[]` `{code:row_id, date:"", model:target_models, symptom, repair:action, cause, *_en}`
- 그 외(기종별 트러블/점검절차) → 해당 `web_tab_id`의 `models[].symptoms`

증상 그룹 키: `category_type|symptom_ko`.  
같은 증상 아래 `causes[]`: `{cause, action, models:[콤마분리], cause_en, action_en, isNew}`.  
`category_type=="점검절차"` 이면 `category: "점검절차"`.

`groups[]`: `{id, name, name_en, memberIds:[web_tab_id…]}` active 그룹만.  
`models[]`: 공통 탭 제외, `{id:web_tab_id, name, name_en, symptoms}`.  
`modelTags`: `data/model_tags.json`.

응답 캐시: DB/WAL/SHM mtime. 관리자 POST/PUT/DELETE `/api/admin*` 후 무효화.  
응답 gzip: Accept-Encoding에 gzip, JSON/HTML/JS/CSS, 1.5KB 이상.

2026-09 기준 규모 대략: 모델 43, 증상 891, 원인 1983, 이력 약 80+, JSON ~850KB.

---

## 6. 라우트 전체

### 페이지

| Method | Path | 권한 | 설명 |
|---|---|---|---|
| GET | `/` | 공개 | `app.html` |
| GET | `/static/img/<name>` | 공개 | 이미지 |
| GET/POST | `/login` | 공개 | 세션 로그인 |
| GET | `/logout` | 세션 | 세션 삭제 후 홈 |
| GET | `/admin` | admin | `/admin/records`로 리다이렉트 |
| GET | `/admin/records` | admin | 데이터 관리 |
| GET | `/admin/groups` | admin | 그룹/탭 |
| GET | `/admin/upload` | admin | 엑셀 원본 |
| GET | `/admin/backup` | admin | DB 백업 모니터 |
| GET | `/admin/audit` | admin | 변경이력 페이지(내비 숨김) |

`@app.before_request`: static 제외하고 `ensure_daily_backup()`.

### API

| Method | Path | 권한 |
|---|---|---|
| GET | `/api/app-data` | 공개 |
| GET | `/api/meta` | 공개(user는 로그인 시) |
| GET/POST | `/api/admin/records` | admin |
| PUT/DELETE | `/api/admin/records/<row_id>` | admin |
| GET/POST | `/api/admin/groups` | admin |
| PUT/DELETE | `/api/admin/groups/<group_id>` | admin, 그룹 삭제 시 소속 탭도 삭제 |
| POST | `/api/admin/tabs` | admin |
| PUT/DELETE | `/api/admin/tabs/<web_tab_id>` | admin |
| GET | `/api/admin/workbooks` | admin |
| GET | `/api/admin/workbooks/<kind>/preview` | admin |
| GET | `/api/admin/workbooks/<kind>/download` | admin |
| POST | `/api/admin/workbooks/<kind>/upload` | admin, 저장+즉시 임포트 |
| POST | `/api/admin/upload` | admin, trouble_db 전용 |
| GET | `/api/admin/template.xlsx` | admin |
| GET | `/api/admin/audit` | admin, 최대 300 |
| DELETE | `/api/admin/audit/<id>` | admin |
| DELETE | `/api/admin/audit` | admin, 전체 삭제 |
| GET | `/api/admin/backups` | admin |
| POST | `/api/admin/backup` | admin, 즉시 수동 백업 |
| POST | `/api/admin/backups/settings` | admin `{auto_daily, hour, minute, keep_days}` |
| GET | `/api/admin/backups/<path:name>/download` | admin |
| POST | `/api/admin/backups/<path:name>/restore` | admin |
| DELETE | `/api/admin/backups/<path:name>` | admin |
| POST | `/api/admin/backups/upload` | admin, SQLite 매직 검사 |

`kind`: `trouble_db` | `category`.  
백업 `name`은 `daily/....db`처럼 경로 포함 가능. `safe_backup_path`는 `..` 차단, `.db`만, `data/backups` 하위만.

레코드 생성 필수: `symptom_ko`, `category_type`, `web_tab_id`.  
목록: `is_deleted=0`, `row_id DESC`, LIMIT 800, q는 row_id/증상/기종/웹탭 LIKE.

---

## 7. 공개 홈 UI (`templates/app.html`) — 현재 동작 그대로

### 7-1. 레이아웃·브랜딩

- sticky 헤더: 그라데이션 `#941444 → #88113C`
- 왼쪽: 흰 사각 마크 `HW` + `HYUNDAI POWER & SYSTEM` + `용접기 트러블슈팅`
- 오른쪽 `.top-actions`: `고객 지원가이드`(모바일에서 숨김), `Admin`(`/login`), `EN` 언어 토글
- Pretendard CDN + Malgun Gothic
- 본문 max-width 1080px, 배경 `#f3f0f2` + 연한 마룬 radial
- 카드 radius 14px, 그림자
- 페이지 제목: 왼쪽 마룬 4px 바
- 푸터: `© HYUNDAI POWER & SYSTEM · 용접기 트러블슈팅 대응 시스템`  
  **「(내부용 프로토타입)」문구 없음**
- 탭 sticky, 활성 탭 하단 마룬 3px

### 7-2. 탭 순서 (왼쪽부터)

1. 증상 검색 `search`
2. 단계별 진단 `wizard`
3. 공통 점검포인트 `common`
4. 사용률 확인 `duty`
5. 공통 기기이상 `machine`
6. 용접결함 `weld`
7. 일상 점검 `daily`
8. 과거 AS 이력 `history`

초기 로드는 **검색만** 그린다. 다른 탭은 처음 들어갈 때 `ensureView()`로 렌더(이미지 src 지연).

### 7-3. 증상 검색 (성능 규칙 — 필수)

구버전은 891개 증상마다 원인 표까지 DOM에 넣어 느렸다. 현재 규칙:

1. 데이터 로드 후 `rebuildSearchIndex()`: 증상+원인(+EN)을 소문자 haystack으로 색인
2. 목록은 **헤더만**. 펼칠 때 `causeBodyHtml()`로 표/절차 생성
3. 한 번에 **50건**. 버튼 `다음 N건 더 보기 (남은 M건)`
4. 검색 input는 80ms debounce. 칩(기종/그룹)은 즉시, `resultLimit` 리셋
5. 검색어가 있고 결과가 12건 이하일 때만 첫 항목 자동 펼침
6. 이벤트는 `#resultList` 위임
7. 점검절차는 번호 원 + 단계 카드, 그 외는 원인/점검및조치/해당기종 표
8. `is_new` 행은 노란 배경 (`#FFF9C4`)

칩: 전체 기종 → 그룹 → 그룹 밖 단독 기종. 그룹 클릭 시 멤버 칩 + `← 전체 기종`.

### 7-4. 단계별 진단

기종 → 증상 → 원인(YES/NO 또는 목록) → 결과.  
진행 바 3스텝. 영문 모드에서 기종별 미번역은 한글 + `(Translation pending)`.

### 7-5. 공통 점검포인트

섹션 0.1 블록도 / 0.2 배선 체크리스트 / 0.3 에러보는법 / 0.4 공통 대응 절차 6단계.  
이미지는 `IMAGES.*` + `_en` 전환.

### 7-6. 사용률 계산

허용사용률 = (정격출력전류 ÷ 실제사용전류)² × 정격사용률.  
100% 이상은 `ok` 초록, 미만 `warn` 마룬.  
케이블 표 2종은 `app.html` 안의 상수 `CABLE_TABLE_1`, `CABLE_TABLE_2` (IEC 60974-12 참고 문구 포함). 모바일은 가로 스크롤.

### 7-7. 공통 기기이상 / 용접결함

`table.simple3`. 데스크톱은 일반 표.  
**모바일(≤680px)**: 행이 카드. 라벨(이상상태/원인/대책) **위**, 본문 **왼쪽 정렬**, `flex-direction:column`.  
`#view-machine`, `#view-weld`에만 이 오버라이드.

### 7-8. 과거 AS 이력

검색어 없으면 최대 80건, 있으면 최대 200건.  
표 열: 접수번호, 장비명, 증상, 원인, 수리내용.  
**모바일도 기기이상과 동일하게 왼쪽 정렬** (`#view-history table.cause-table`).

### 7-9. 일상 점검

`daily_checks`를 title별로 묶어 카드+불릿.

### 7-10. i18n

`data-en`, `data-en-placeholder`. 토글 시 `dataset.ko`에 원문 저장.  
EN 버튼 텍스트는 `한국어` ↔ `EN`.

---

## 8. 관리자 UI — 현재 합의된 모습

내비: 홈, 데이터 관리, 그룹/탭, 엑셀 원본, DB 백업, 로그아웃. **변경이력 메뉴는 제거.**

### 8-1. 데이터 관리

열 순서:

행ID | 그룹 | 웹탭ID | 분류 | 해당기종 | 증상(KO) | 원인(KO) | 조치(KO) | 신규 | 관리

- 행ID·그룹·분류·해당기종·원인·조치·신규·관리: **가운데 정렬**
- 웹탭ID: **왼쪽**, 그룹 쪽에 붙게 padding-left 0, 너비 약 78px
- 그룹~해당기종·원인·조치는 **말줄임/더보기 없음**. `white-space:pre-wrap`, 전체 표시
- 원인/조치 셀 클래스 `cell-full`
- 관리: 수정 / 삭제. sticky 없음(예전에 가려져 수정 버튼이 안 보였음)
- 수정 다이얼로그: 아무 곳이나 드래그(`makeDialogDraggable`). KO textarea 크게, 배경 `#faf8f9`

### 8-2. 그룹/탭

그룹·웹탭 각각 **삭제 버튼** 있음. 그룹 삭제 시 소속 탭 삭제.

### 8-3. 엑셀 원본

`trouble_db`, `category` 미리보기/다운로드/업로드. 업로드하면 즉시 DB 반영.

### 8-4. DB 백업 모니터

마룬 헤더 + 상태 뱃지(사용중 초록 / 대기 노랑 / 꺼짐 회색).  
카드 3: 다음 실행, 마지막 성공, 보관 파일 수.  
체크: 일일 자동 백업 사용. 시/분/보관(일) + 설정 저장.  
기본: `auto_daily=true`, hour=2, minute=0, keep_days=30 (`settings.json`에 hour가 없으면 코드 기본 2시).  
수동 백업 버튼. **백업된 DB 업로드 영역은 제거됨.**  
파일 표 작업: **다운로드 | 삭제 | 복원** (복원은 삭제 오른쪽).  
오래된 `.db`는 `keep_days`로 삭제.

일일 백업: 서버가 떠 있고, 설정 시각이 지났고, 오늘 `pns_as_daily_YYYYMMDD.db`가 없을 때 요청마다 1회.

복원: 대상 복사 → `troubleshooting.db-wal/shm` 삭제 → 이동 → 커넥션 재오픈.

---

## 9. 프론트 데이터 조립 의사코드 (재구현용)

```
records = trouble_records where is_deleted=0
for rec in records:
  if category is 공통 기기이상: machine.append
  elif category is 용접결함: weld.append
  elif category starts with 과거 AS: history.append
  else: by_tab[web_tab_id].append
for tab in web_tabs (skip 공통(전기종)):
  models.append({id, name, symptoms: group by (category|symptom)})
```

공개 검색 필터 haystack = 증상KO + 증상EN + 각 원인KO + 원인EN (조치는 검색 안 함 — 현재 동작).

---

## 10. 현대 PNS 사이트 연동 (부가, 본 앱 밖)

데스크톱 `index.skin.php` 채용정보 오른쪽에 **용접기A/S** 링크 → `http://43.201.229.107:5005/`.  
로컬 미리보기: `static/pns-index-preview.html`. 본 Flask 앱 복구에 필수는 아님.

---

## 11. 운영 중 수정 이력 (이 상태로 맞출 것)

1. 관리 표 줄맞춤, 열 추가, 더보기 도입 후 **전부 삭제**(잘림/멈춤 이슈)
2. 수정 팝업 드래그, KO 가독성
3. 그룹/탭 삭제
4. 일일자동백업 UI, 업로드 영역 삭제, 삭제 옆 복원
5. 홈 푸터 `(내부용 프로토타입)` 삭제
6. 홈 UI 정돈(헤더/탭/카드/검색 툴바)
7. 증상 검색 속도: 지연 렌더 + 50건 페이지 + 인덱스 + 다른 탭 지연 로드 + gzip/캐시
8. 모바일 공통기기이상·용접결함·과거AS **좌측 정렬**

---

## 12. 재구축 체크리스트

코드가 다시 살아난 뒤 아래가 모두 같으면 현재와 동일한 시스템이다.

- [ ] `python app.py` 후 5005 응답
- [ ] 홈 8개 탭, Admin/EN, 푸터에 프로토타입 문구 없음
- [ ] 증상 검색이 전체 기종에서 즉시 목록(50건)이 뜨고, 펼쳐야 표가 나옴
- [ ] 기종 칩·검색어 동작, 점검절차 태그
- [ ] 단계별 진단 YES/NO
- [ ] 공통 점검 이미지 3종
- [ ] 사용률 계산식과 케이블 표
- [ ] 공통 기기이상 / 용접결함 표
- [ ] 일상 점검 카드
- [ ] 과거 AS 검색
- [ ] 모바일에서 기기이상·용접결함·AS이력이 라벨 위 + 본문 왼쪽
- [ ] admin/admin 로그인 → 데이터관리 표 열/정렬/전체문장/드래그 수정창
- [ ] 그룹·탭 삭제
- [ ] 엑셀 업로드 임포트
- [ ] 백업 모니터, 수동백업, 다운로드/삭제/복원, 일일 자동

데이터 건수가 맞는지: 관리자 검색 없이 목록 상한 800. 전체 건수는 DB `SELECT COUNT(*) FROM trouble_records WHERE is_deleted=0`.

---

## 13. 이 문서로 복구할 수 있는 것 / 없는 것

**가능:** 앱 구조, 화면 규칙, API, 스키마, 임포트 규칙, 백업 동작, UX 합의사항.  
**불가(바이너리):** 실제 레코드 내용, 엑셀 원본, 이미지 픽셀, 기존 비밀번호 해시, WAL 내용.

데이터까지 현재와 같게 하려면 **반드시** 아래 중 하나를 함께 보관한다.

1. `data/troubleshooting.db` (+ 가능하면 최신 `data/backups/…/*.db`)
2. `data/source/` 또는 `data/uploads/`의 엑셀 + `html_meta.json` + `model_tags.json`
3. `static/img/` 6파일

권장 백업 세트: 이 `READMEv1.md` + `data/backups/daily/` 최신본 + `static/img/` + 전체 소스 폴더 zip.
)
