# structured-design-harness

> [!NOTE]
> 이 레포의 커밋, 이슈, PR은 완성된 작업을 기능 단위로 나눠 2026-12-13에 다시 올린 것입니다. 실제 개발 순서와 시점은 이 이력과 다릅니다. 나눈 단계마다 그 시점의 코드로 `poe check`를 통과합니다.

이벤트 페이지 요청을 디자인 시스템 규칙에 맞는 디자인 파일(JSON)로 바꾸는 에이전트용 하네스입니다.

- 역할 분리: LLM은 요청 해석과 선택만 맡고, 규칙 준수는 하네스의 결정론적 검증기가 판정
- 제공 방식: 요청자의 에이전트가 MCP 도구로 호출. 하네스는 LLM을 부르지 않음
- 작업 규약: [AGENTS.md](AGENTS.md)

## 실행

Python 3.13과 Poetry가 필요합니다.

```bash
poetry env use python3.13 && poetry install
poetry run poe check                       # format, lint, mypy strict, 테스트
```
