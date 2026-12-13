# 이벤트 유형 추가

새 이벤트 유형(예: 순위 없는 참여 이벤트)을 더할 때의 절차다. 지금 유형은
`ranking_with_participation` 하나라, 아래 파일들을 그 유형의 것과 나란히 두고 따라 만들면 된다.

## 1. 유형 이름을 등록한다

- `src/domain/model/catalog.py`의 `EventType`에 값을 더한다. 값이 스펙 파일 이름과 정답 예시 폴더 이름이 된다
- 브리프와 디자인 파일의 `event_type`은 이 열거형으로만 읽히므로, 등록하지 않은 유형은 스키마 층에서 막힌다

## 2. 스펙 파일을 쓴다

`specs/<유형>.json`. `SpecFiles`가 읽어 `EventSpec`으로 디코딩한다.

| 칸 | 내용 |
| --- | --- |
| `event_type`, `version` | 유형 이름과 `<유형>@1` 형식의 버전 |
| `description` | 이 유형이 어떤 페이지인지 |
| `sections` | 섹션 역할(`SectionRole`)의 순서. 섹션마다 `requirement`(`always`, `if_prizes`, `optional`), 쓸 수 있는 `blocks`, 배치 안내 `layout_note` |
| `brief_required` | 브리프에 꼭 있어야 하는 칸. 경품이 있을 때(`brief_required_if_prizes`), 고정 시점일 때(`brief_required_if_freeze_at_date`)의 추가 칸 |
| `questions` | 필수 칸이 비었을 때 요청자에게 되물을 질문(칸 이름 → 질문) |
| `playbook` | 에이전트의 작업 순서. `describe_spec` 도구가 정답 예시와 함께 에이전트에게 준다 |

- 섹션 구성처럼 유형마다 달라지는 판정은 여기 선언으로 두고, 검사 코드(`spec_check.py`)는 선언을 읽기만 한다
- 지금 모델에 없는 브리프 값, 섹션 역할, 블록이 필요하면 `src/domain/model/`부터 넓힌다. 렌더러(`src/infrastructure/html_renderer.py`)에도 새 블록을 그리는 코드가 필요하다
- 새 데이터 소스가 필요하면 `DataSource`와 `SOURCE_RULES`(`catalog.py`), 조회 패턴(`src/infrastructure/sqlite_books.py`), `data/books.sql`을 함께 고친다. 임의 쿼리는 받지 않는다는 원칙은 그대로다

## 3. 정답 예시를 만든다

`specs/golden/<유형>/`에 네 파일을 둔다.

| 파일 | 내용 |
| --- | --- |
| `request.txt` | 가상 요청 원문. 실제 회사, 행사, 상품, 회원 정보는 쓰지 않는다 |
| `brief.json` | 그 요청의 브리프. 사실 값마다 원문 근거 구간을 단다 |
| `page.json` | 모든 검증 층을 통과하는 디자인 파일 |
| `meta.json` | 이 예시를 승인할 때의 `spec_version` |

- 정답 예시는 에이전트에게 보여 주는 본보기이자 테스트의 기준이다. 스펙 버전을 올리면 예시를 다시 확인하고 `spec_version`을 고친다

## 4. 테스트를 더한다

- `tests/specs/test_golden_examples.py`와 `tests/builders.py`는 지금 `ranking_with_participation`에 고정되어 있다. 새 유형도 "정답 예시가 모든 층을 통과한다", "정답 예시의 `spec_version`이 스펙 버전과 같다"를 검사하도록 테스트를 넓힌다
- 새 유형에만 해당하는 규칙을 더했다면 [규칙 추가·변경](rules.md) 절차를 따른다
- `poetry run poe check` 전체를 통과시킨다

## 5. 에이전트로 확인한다(선택)

- `tools/run_demo.py`의 시나리오(요청 원문과 요청자 답 상수, `converse`)를 본떠 새 유형의 가상 요청을 돌려 보면, 플레이북과 질문이 실제 에이전트에게 통하는지 볼 수 있다
- 실행은 `claude -p` 호출이라 비용이 든다. 회차마다 비용이 `claude_runs.json`에 남는다
