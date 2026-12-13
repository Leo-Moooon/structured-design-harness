# AGENTS.md

이 레포에서 작업하는 모든 코딩 에이전트(Claude Code, Codex 등)를 위한 단일 규약 문서다.
`CLAUDE.md`는 이 파일을 가리키기만 한다 — 규약을 두 곳에 두지 않는다.

## 프로젝트 개요

Structured Design Harness는 디자인 시스템을 **데이터**로 다룬다. 이벤트 페이지를 픽셀이 아니라
토큰·컴포넌트로 이뤄진 구조(DSL JSON)로 정의하고, 그 구조를 검증·렌더링하는 결정론적 도구를 제공한다.
생성은 에이전트가 맡고, 규칙은 이 하네스가 지킨다.

* **하네스 본체**(domain·application·infrastructure)는 결정론적이고 테스트 가능해야 한다
* CLI·MCP·자체 에이전트는 모두 같은 usecase를 부른다. 규칙을 표면(surface)마다 따로 두지 않는다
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
├── api/              # Presentation (CLI, 이후 MCP)
├── application/      # Use Case (validate, render 등)
├── domain/
│   ├── model/        # 토큰·컴포넌트·EventPage(애그리거트 루트)
│   └── service/      # 도메인 서비스 (불변식 검사 등)
└── infrastructure/   # 렌더러 등 외부 표현
specs/                # 이벤트 유형별 스펙(JSON)
```

### 주요 도메인 용어

| 용어 | 뜻 |
| --- | --- |
| 토큰(Token) | 디자인 시스템이 허용하는 값(색·글자·간격). 열거형이라 밖의 값은 만들 수 없다 |
| 컴포넌트(Component) | 페이지를 이루는 단위(Hero, Cta 등). 속성은 토큰으로만 채운다 |
| `EventPage` | 애그리거트 루트. 페이지 전체에 걸친 불변식을 가진다 |
| 위반(Violation) | 검증 실패 하나. `rule`·`path`·`message`·`hint`를 가진다 |
| 스펙(Spec) | 이벤트 유형별 섹션 구성·제약 선언 |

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
