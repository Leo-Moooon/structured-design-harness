# structured-design-harness

> [!NOTE]
> 이 레포의 커밋, 이슈, PR은 완성된 작업을 기능 단위로 나눠 2026-12-13에 다시 올린 것입니다. 실제 개발 순서와 시점은 이 이력과 다릅니다. 나눈 단계마다 그 시점의 코드로 `poe check`를 통과합니다.

이벤트 페이지 요청을 디자인 시스템 규칙에 맞는 디자인 파일(JSON)로 바꾸는 에이전트용 하네스입니다.

- 역할 분리: LLM은 요청 해석과 선택만 맡고, 규칙 준수는 하네스의 결정론적 검증기가 판정
- 제공 방식: 요청자의 에이전트가 MCP 도구로 호출. 하네스는 LLM을 부르지 않음
- 작업 규약: [AGENTS.md](AGENTS.md)

## 문서

문서는 두 가지입니다.

| 문서 | 다루는 것 |
|---|---|
| [제안서](docs/specs/proposal.md) | 문제, 핵심 결정, 기술 설계와 서비스 제공 방식, 판단과 트레이드오프. 다른 문서 없이 읽히도록 작성했고, PoC의 범위와 결과만 이 레포로 넘김 |
| [PoC 보고서](docs/specs/evaluation.md) | PoC 범위와 MVP 설계의 차이, 시연 요청, 시연 지표와 결과, 시간과 비용, 발견한 한계, 메시지 기록 훅 확인, 재현과 디버깅 |

두 문서는 처음 읽는 분을 위해 몇몇 용어를 코드와 다르게 씁니다. 코드의 용어와는 이렇게 대응합니다.

| 제안서 | 코드 |
|---|---|
| 페이지 명세 | 디자인 파일(`EventPage`) |
| 요청서 | 브리프(`Brief`) |
| 필드 | 칸 |
| 재질문 | 되묻기 |
| 메시지 기록 훅 | 요청자 창구(`requester` 행위자)의 하나. 시연 실행 스크립트와 승인 CLI도 요청자 창구 |

## 제안서의 구성 요소가 코드에서 어디 있나

스키마, 규칙 ID, 도구 목록처럼 코드로 정해진 것은 코드가 원본입니다.

- **토큰, 컴포넌트, 디자인 파일 스키마**
  - 코드: `src/domain/model/token.py`, `component.py`, `page.py`
  - 테스트: `tests/docs/test_design_doc_examples.py`(제안서 예시가 스키마로 읽히는지)
- **유형별 스펙, 정답 예시**
  - 코드: `specs/ranking_with_participation.json`, `specs/golden/`
  - 테스트: `tests/specs/test_golden_examples.py`
- **동작과 데이터 소스 카탈로그**
  - 코드: `src/domain/model/catalog.py`, `src/domain/service/catalog_check.py`
  - 테스트: `tests/domain/service/test_catalog_check.py`
- **도서 데이터 조회**
  - 코드: `data/books.sql`, `src/infrastructure/sqlite_books.py`
  - 테스트: `tests/infrastructure/test_sqlite_books.py`
- **근거 기반 요청서**
  - 코드: `src/domain/model/brief.py`, `src/domain/service/brief_check.py`, `normalize.py`
  - 테스트: `test_brief_check.py`, `test_normalize.py`
- **사실 검사(요청서 참조, 문구 속 날짜와 수)**
  - 코드: `src/domain/service/fact_check.py`, `claims.py`
  - 테스트: `test_fact_check.py`
- **검증 층과 위반 형식**
  - 코드: `src/domain/service/validator.py`, `src/domain/model/violation.py`
  - 테스트: `test_spec_check.py`, `test_invariant.py`
- **범위 지정 패치와 전체 거부**
  - 코드: `src/domain/service/patch.py`, `src/application/usecases/harness.py`(`_patch`)
  - 테스트: `test_patch.py`, `tests/application/test_harness.py`
- **행위자와 입구(턴과 승인은 요청자 창구만)**
  - 코드: `src/api/http/app.py`, `src/api/mcp/server.py`
  - 테스트: `tests/api/`
- **메시지 기록 훅 샘플**
  - 코드: `tools/hooks/record_message.py`
  - 테스트: `tests/api/test_record_message_hook.py`
- **추적 로그, 체크포인트, 재실행**
  - 코드: `src/application/usecases/harness.py`(`_trace`), `replay.py`, `sdh replay`(`src/__main__.py`, `src/api/wiring.py`)
  - 테스트: `tests/application/test_replay.py`, `tests/api/test_cli.py`
- **미리보기(기준 화면)**
  - 코드: `src/infrastructure/html_renderer.py`
  - 테스트: `tests/infrastructure/test_html_renderer.py`

## 구조

```
요청자 창구(메시지 기록 훅) ─HTTP(requester)─────────────────▶ HTTP API(세션, 추적 로그) ─▶ usecase ─▶ 도메인
요청자의 에이전트 ─MCP─▶ MCP 서버(로컬, 로직 없음) ─HTTP(agent)──▶ HTTP API
CLI(추적 로그 조회, 승인 대행) ─HTTP(designer, requester)───────▶ HTTP API
```

- 행위자: 들어온 입구가 정함. 시연에서는 `X-SDH-Actor` 헤더가 인증을 대신함
- 권한: 턴(요청 원문과 이후 메시지)과 승인은 요청자 창구만 씀. 에이전트는 검사, 패치, 조회만 호출
- 승인: 검사를 통과한 디자인 파일만 승인. 승인되면 요청서와 디자인 파일이 잠김. 디자이너 검토는 세션 밖 절차
- 동시성: 세션 파일에 쓰는 것은 HTTP API 서버 하나. 한 세션의 호출은 세션별 잠금으로 차례로 처리

| 경로 | 내용 |
|---|---|
| `src/domain` | 요청서(근거 구간), 디자인 파일(컴포넌트, 토큰, 레이아웃 어휘, 요청서 참조), 검증기(스키마 → 스펙 → 불변식 → 카탈로그 → 사실), 범위 지정 패치 |
| `src/application/usecases/harness.py` | 도구 하나가 usecase 하나. 조회, 입구에서 막힌 호출, 내부 오류까지 호출마다 추적 로그를 한 줄 기록 |
| `src/infrastructure` | 파일 세션 저장소, 스펙 파일, SQLite 도서 데이터 소스, HTML 렌더러 |
| `data/books.sql` | 시연용 가상 도서 데이터. 스키마와 데이터를 담은 SQL 텍스트 |
| `src/api` | HTTP API(FastAPI), MCP 서버(HTTP 대리자), CLI(`sdh`) |
| `specs/` | 이벤트 유형별 스펙과 정답 예시(가상 데이터) |

## 도서 데이터

도서 목록은 에이전트가 만들지 않고, 하네스가 데이터 소스에서 조회합니다.

- 데이터: `data/books.sql`. 가상 도서 245권과 연도별 독서 통계(2025, 2026). 실제 서비스의 도서나 통계가 아님
- 테이블: `books`(제목, 저자, 장르, 연재 여부, 표지, 판본 묶음), `reading_stats`(연도별 완독 수, 열람 수, 추천 수)
- 조회: 하네스가 시작할 때 메모리 SQLite에 불러옴. 데이터 소스마다 조회 패턴을 하나씩 고정하고, 요청서의 데이터 조건(장르, 연도, 정렬 지표, 개수)은 파라미터로만 넘김. 임의 쿼리는 받지 않음
  - `most_read`: 연재작이 아닌 책을 장르와 연도로 거르고, 완독 수나 열람 수로 정렬
  - `serial_ranking`: 연재작을 장르와 연도로 거르고, 추천 수 등으로 정렬
- 한계: 고정 시점(`freeze_date`)은 기록만 하고 조회에는 쓰지 않음. 시연 데이터에 날짜별 통계가 없음
- 직접 보기: `sqlite3 :memory: ".read data/books.sql" "SELECT title, genre FROM books LIMIT 5"`

## 실행

Python 3.13과 Poetry가 필요합니다.

```bash
poetry env use python3.13 && poetry install
poetry run poe check                       # format, lint, mypy strict, 테스트

poetry run sdh serve                       # HTTP API (127.0.0.1:8765, 세션은 var/sessions)
SDH_API_URL=http://127.0.0.1:8765 poetry run sdh mcp   # MCP 서버(stdio). 에이전트의 MCP 설정에 이 명령을 넣음

poetry run sdh approve <세션 ID>                        # 요청자 창구를 대신한 승인(통과한 파일만, 승인 뒤 잠김)
poetry run sdh trace <세션 ID> --summary                # 추적 로그 요약(HTTP API 경유)
poetry run sdh replay <세션 ID 또는 세션 폴더>             # 이의 처리용 재실행. 판정이 재현되는지 확인(세션 폴더는 읽기만 함)
```

## 시연

시연은 아래 명령으로 다시 돌릴 수 있습니다.

- 에이전트: `claude -p` 독립 세션. 내장 도구를 끄고 이 하네스의 MCP 도구만 허용해, 하네스를 거치지 않고는 아무것도 만들 수 없게 함
- 요청자 창구: 실행 스크립트가 대본의 요청자 메시지를 HTTP API에 턴으로 남기고, 에이전트에는 `[세션 ID, 턴 번호]`를 붙여 전달

```bash
poetry run python tools/run_demo.py s1 --runs 5          # 요청 3을 5번 생성
poetry run python tools/run_demo.py s2                   # 요청 1: 발표일을 지어내지 않고 되묻는지
poetry run python tools/run_demo.py s3s4 --base examples/s1_request3/run1   # 요청 6(국소 수정), 요청 7(거절)
poetry run python tools/run_demo.py all --runs 5         # 위 셋을 차례로
poetry run python tools/summarize_demo.py                # examples/summary.md
poetry run python tools/replay_session.py examples/*/run*   # 추적 로그를 다시 돌려 판정이 같은지 확인. 기록 뒤 규칙이 바뀌었으면 그 사실과 함께 판정만 비교
```

### 메시지 기록 훅으로 돌리기

실제 구성처럼 Claude Code의 UserPromptSubmit 훅이 원문을 먼저 기록하게 하려면 아래처럼 설정하시면 됩니다.

- 훅: `tools/hooks/record_message.py`를 훅으로 연결(`examples/hook_e2e/settings.example.json`). 설정 파일의 `<레포>`는 이 레포의 절대 경로로 변경
- 스킬: 슬래시 명령용 스킬 `tools/hooks/skills/event-page/`를 작업 폴더의 `.claude/skills/`에 복사

```bash
poetry run sdh serve
claude -p "/event-page <요청>" --settings examples/hook_e2e/settings.example.json --mcp-config <sdh MCP 설정> --allowedTools mcp__sdh
claude -p "승인" --resume <대화 ID> --settings examples/hook_e2e/settings.example.json --mcp-config <sdh MCP 설정> --allowedTools mcp__sdh
```

- 기록 범위: `/event-page <요청>`으로 시작한 대화만 기록. 명령 없이 시작한 대화는 건드리지 않음
- 세션: 명령 뒤 요청으로 세션을 열고(원문 0번 턴), 이후 메시지를 턴으로 기록. 메시지가 "승인" 하나면 승인 호출
- 원문 수신: 훅은 슬래시 명령을 펼치기 전 원문을 받음(명령 파일과 스킬 모두 확인)
- 전달: 세션 ID와 턴 번호를 에이전트 문맥으로 넘김. 기록에 실패하면 메시지를 에이전트에 넘기지 않음
- 상태 파일: 클라이언트 대화 ID와 세션 ID의 짝은 `SDH_HOOK_STATE`(기본 `~/.sdh/hook_sessions.json`)에 저장
- 기록: 요청 1을 세 턴 돌린 결과가 `examples/hook_e2e/`에 있음(0.34달러)

### 회차별 산출물

회차마다 `examples/<시나리오>/<회차>/`에 아래 파일이 남습니다.

| 파일 | 내용 |
|---|---|
| `transcript.md` | 요청자 메시지와 에이전트 답 |
| `brief.json` | 확정된 요청서. 사실 값마다 원문 근거 구간 포함 |
| `page.json` | 디자인 파일 |
| `preview.html` | HTML 미리보기(기준 화면) |
| `trace.jsonl` | 도구 호출 추적 로그 |
| `checkpoints/` | 세션 상태 버전별 체크포인트. 그때 조회한 도서 목록(데이터 스냅숏) 포함. 재실행은 이 스냅숏으로 돎 |
| `claude_runs.json` | 에이전트 세션의 턴 수, 토큰, 비용, 시간. `cost_usd`는 그 턴의 비용(누적값의 증가분) |
