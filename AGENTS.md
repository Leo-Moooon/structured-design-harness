# AGENTS.md

이 레포에서 작업하는 모든 코딩 에이전트(Claude Code, Codex 등)를 위한 단일 규약 문서다.
`CLAUDE.md`는 이 파일을 가리키기만 한다 — 규약을 두 곳에 두지 않는다.

## 프로젝트 개요

Structured Design Harness는 디자인 시스템을 **데이터**로 다룬다. 이벤트 페이지를 픽셀이 아니라
토큰·컴포넌트로 이뤄진 구조(디자인 파일 JSON)로 정의하고, 그 구조를 검증·렌더링하는 결정론적 도구를 제공한다.
요청 해석과 생성은 요청자의 에이전트가 MCP 도구로 맡고, 규칙 판정은 이 하네스가 한다. 하네스는 LLM을 부르지 않는다.

* **하네스 본체**(domain·application·infrastructure)는 결정론적이고 테스트 가능해야 한다
* HTTP API·MCP·CLI는 모두 같은 usecase를 부른다. 규칙을 입구마다 따로 두지 않는다
* 검증 결과는 **에이전트가 읽고 고칠 수 있어야 한다**: 위치(JSON 경로)·규칙 ID·고치는 방향을 함께 낸다

## 명령

```bash
poetry install                      # 의존성 설치
poetry run poe check                # 전체 검사 (format-check, lint, type-mypy, test)
poetry run poe test                 # 테스트
poetry run pytest tests/domain -v   # 일부 테스트
```

**Python 3.13으로 고정한다.** `poetry env use python3.13`

## 아키텍처

Clean Architecture(DDD 계층).

```
src/
├── api/              # 입구: HTTP API(FastAPI), MCP 서버(HTTP 대리자), CLI(sdh), 조립(wiring)
├── application/      # 세션 usecase(도구 하나에 usecase 하나, 추적 로그), 재실행
├── domain/
│   ├── model/        # 토큰·컴포넌트·EventPage(애그리거트 루트)·Brief·위반·카탈로그
│   └── service/      # 검증 층(스펙·불변식·카탈로그·사실), 범위 지정 패치
└── infrastructure/   # 파일 세션 저장소, 스펙 파일, SQLite 도서 데이터, HTML 렌더러
specs/                # 이벤트 유형별 스펙(JSON)과 정답 예시
data/                 # 시연용 가상 도서 데이터(SQL 텍스트)
tools/                # 시연 실행·요약, 재실행 스크립트, 메시지 기록 훅 샘플, 문서 변환
examples/             # 시연 회차별 기록
docs/                 # 제출 문서(specs/)와 작업 가이드(guides/)
```

* `src/domain` 코드와 유형별 스펙 파일의 해시가 규칙 버전이 된다. 이 둘을 바꾸면 기존 기록의 재실행 결과에 드러난다

### 주요 도메인 용어

| 용어 | 뜻 |
| --- | --- |
| 토큰(Token) | 디자인 시스템이 허용하는 값(색·글자·간격). 열거형이라 밖의 값은 만들 수 없다 |
| 컴포넌트(Component) | 페이지를 이루는 단위(Hero, Cta 등). 속성은 토큰으로만 채운다 |
| `EventPage` | 애그리거트 루트. 페이지 전체에 걸친 불변식을 가진다 |
| 위반(Violation) | 검증 실패 하나. `rule`·`path`·`message`·`hint`를 가진다 |
| 스펙(Spec) | 이벤트 유형별 섹션 구성·제약 선언 |
| 브리프(`Brief`) | 요청에서 확정한 값. 사실 값마다 요청자 원문의 근거 구간(턴 번호와 인용)을 가진다. 제출 문서에서는 "요청서" |
| 세션 | 요청 한 건. 턴, 브리프와 디자인 파일의 버전, 추적 로그, 체크포인트를 담는다 |
| 행위자 | 호출한 쪽(`requester`·`agent`·`designer`). 입구가 정한다. 턴과 승인은 요청자 창구만 쓴다 |
| 추적 로그 | 도구 호출마다 한 줄(`trace.jsonl`). 입력·출력·규칙 버전·상태 버전을 남기고, 재실행의 입력이 된다 |

## 가이드와 도구

작업 종류에 따라 먼저 읽는다.

* **규칙을 더하거나 고칠 때**: [docs/guides/rules.md](docs/guides/rules.md)
* **이벤트 유형을 더할 때**: [docs/guides/event-types.md](docs/guides/event-types.md)
* **판정을 재현할 때**: `poetry run sdh replay <세션 ID 또는 세션 폴더>`
* **제출 문서를 고칠 때**: 원고는 `docs/specs/*.md`다. 고친 뒤 `python tools/md2html.py docs/specs/<문서>.md`로 HTML을 다시 만든다. PDF는 그 HTML을 브라우저에서 A4로 인쇄한다

## 코드 컨벤션

* **데이터 모델**: `dataclasses` 대신 `msgspec.Struct`
* **Enum**: `enum.StrEnum` + `enum.auto()`(값이 토큰 이름이면 명시 문자열)
* **타입 검사**: `[tool.mypy] strict = true`
* **도메인 invariant은 타입과 제약으로 경계에서 막는다.** 토큰은 열거형, 개수 제약은 `Meta(ge=…, le=…)`

### 메시지와 주석

* **밖으로 나가는 런타임 문자열은 존댓말.** 위반 메시지·CLI 출력 등은 "…합니다"/"…하세요"
* **docstring·주석은 평서체.**
* **docstring은 그 대상의 관심사만 기술한다.**

## 테스트 (TDD)

* **테스트를 먼저 쓰고 실패를 확인한 뒤 구현한다.** 코드 변경과 대응 테스트는 같은 커밋에 묶는다
* **Fixture 의존성 최소화** — 테스트 데이터는 테스트 안에서 직접 만들어 의도를 명시한다
* **무분별한 mock 금지** — Fake 클래스나 spy를 권한다
* **중복 테스트 금지**
* **커버리지 하한 75%**

## Git

* **커밋 메시지**: 영어. `feat:`/`fix:`/`chore:`/`docs:`/`refactor:`/`test:` 태그로 시작한다
* **검증 cycle이 다른 변경은 커밋을 분리한다**
* **커밋 전에 `poetry run poe check` 전체를 통과시킨다**
