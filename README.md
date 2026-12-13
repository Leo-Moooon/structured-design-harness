# structured-design-harness

> [!NOTE]
> 이 레포의 커밋, 이슈, PR은 완성된 작업을 기능 단위로 나눠 2026-12-13에 다시 올린 것입니다. 실제 개발 순서와 시점은 이 이력과 다릅니다. 나눈 단계마다 그 시점의 코드로 `poe check`를 통과합니다.

이벤트 페이지 요청을 디자인 시스템 규칙에 맞는 디자인 파일(JSON)로 바꾸는 에이전트용 하네스입니다.

- 역할 분리: LLM은 요청 해석과 선택만 맡고, 규칙 준수는 하네스의 결정론적 검증기가 판정
- 제공 방식: 요청자의 에이전트가 MCP 도구로 호출. 하네스는 LLM을 부르지 않음
- 작업 규약: [AGENTS.md](AGENTS.md)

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
```
