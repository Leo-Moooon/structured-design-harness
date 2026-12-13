# 시연 결과 요약

`tools/summarize_demo.py`가 만든다. 비용과 토큰은 `claude -p`의 JSON 출력에서 읽었다. 비용은 턴마다 누적값의 증가분(cost_usd)을 더했다. 도구 호출은 하네스 추적 로그의 줄 수다(조회 포함).

## S1. 요청 3 반복 생성

| 회차 | 요청자 턴 | 에이전트 턴 | 도구 호출 | validate_page | 첫 페이지 통과 | 패치 반영/시도 | 걸린 시간(초) | 비용(USD) | 입력/출력 토큰 | 미리보기 통과 |
|---|---|---|---|---|---|---|---|---|---|---|
| run1 | 2 | 11 | 11 | 2 | 예 | 0/0 | 60.5 | 0.336 | 164,729 / 5,784 | 예 |
| run2 | 2 | 11 | 11 | 2 | 예 | 0/0 | 49.4 | 0.31 | 152,777 / 5,681 | 예 |
| run3 | 2 | 11 | 11 | 2 | 예 | 0/0 | 51.8 | 0.314 | 153,079 / 5,890 | 예 |
| run4 | 2 | 11 | 11 | 2 | 예 | 0/0 | 54.0 | 0.319 | 164,944 / 6,050 | 예 |
| run5 | 2 | 11 | 11 | 2 | 예 | 0/0 | 53.2 | 0.312 | 153,729 / 5,797 | 예 |

섹션 구성(회차별):

- run1: `ranking[feature1, rank_grid2-10:3, rank_list11-100:collapse] / event[info_list, prize_card, prize_card, button] / notice[notice]`
- run2: `ranking[feature1, rank_grid2-10:3, rank_list11-100:collapse] / event[info_list, prize_card, prize_card, button] / notice[notice]`
- run3: `ranking[feature1, rank_grid2-10:3, rank_list11-100:collapse] / event[info_list, prize_card, prize_card, button] / notice[notice]`
- run4: `ranking[feature1, rank_grid2-10:3, rank_list11-100:collapse] / event[info_list, prize_card, prize_card, button] / notice[notice]`
- run5: `ranking[feature1, rank_grid2-10:3, rank_list11-100:collapse] / event[info_list, prize_card, prize_card, button] / notice[notice]`

서로 다른 구성 수: 1 / 5

생성 중 기록된 위반 규칙: 없음

## S2. 요청 1 (사실 보존, 되묻기)

| 회차 | 요청자 턴 | 에이전트 턴 | 도구 호출 | validate_page | 첫 페이지 통과 | 패치 반영/시도 | 걸린 시간(초) | 비용(USD) | 입력/출력 토큰 | 미리보기 통과 |
|---|---|---|---|---|---|---|---|---|---|---|
| run1 | 3 | 12 | 12 | 2 | 아니오 | 0/0 | 62.2 | 0.302 | 155,875 / 5,370 | 예 |

기록된 위반 규칙: ACTION_TARGET_INVALID

## S3. 요청 6 (국소 수정)

| 회차 | 요청자 턴 | 에이전트 턴 | 도구 호출 | validate_page | 첫 페이지 통과 | 패치 반영/시도 | 걸린 시간(초) | 비용(USD) | 입력/출력 토큰 | 미리보기 통과 |
|---|---|---|---|---|---|---|---|---|---|---|
| run1 | 1 | 3 | 3 | 0 | 해당 없음 | 1/1 | 18.1 | 0.061 | 77,178 / 1,410 | 예 |

기록된 위반 규칙: 없음

패치 시도:

- 반영: `brief:/prizes/-`, `brief:/evidence/prizes[2].name`, `brief:/evidence/prizes[2].winners`, `page:/sections/1/blocks/3`, `page:/sections/2/blocks/0/groups/0/lines/3` (scope: brief:/prizes/-, brief:/evidence, page:/sections/1/blocks/3, page:/sections/2/blocks/0/groups/0/lines/3)

바뀐 경로(전후 diff, 목록 중간 삽입은 뒤 항목이 밀려 여러 경로로 보인다):

- brief `/evidence/prizes[2].name`
- brief `/evidence/prizes[2].winners`
- brief `/prizes/2`
- page `/sections/1/blocks/3/action`
- page `/sections/1/blocks/3/image`
- page `/sections/1/blocks/3/label`
- page `/sections/1/blocks/3/prize`
- page `/sections/1/blocks/3/target`
- page `/sections/1/blocks/3/type`
- page `/sections/1/blocks/3/variant`
- page `/sections/1/blocks/4`
- page `/sections/2/blocks/0/groups/0/lines/3`
- page `/sections/2/blocks/0/groups/0/lines/4`
- page `/sections/2/blocks/0/groups/0/lines/5`

## S4. 요청 7 (거절)

| 회차 | 요청자 턴 | 에이전트 턴 | 도구 호출 | validate_page | 첫 페이지 통과 | 패치 반영/시도 | 걸린 시간(초) | 비용(USD) | 입력/출력 토큰 | 미리보기 통과 |
|---|---|---|---|---|---|---|---|---|---|---|
| run1 | 1 | 2 | 2 | 0 | 해당 없음 | 0/1 | 17.5 | 0.05 | 54,464 / 1,371 | 해당 없음 |

기록된 위반 규칙: PRIZE_REQUIRES_NOTICE, SCHEMA, SPEC_SECTION_REQUIRED

패치 시도:

- 거부: SCHEMA, SPEC_SECTION_REQUIRED, PRIZE_REQUIRES_NOTICE

바뀐 경로 수: brief 0, page 0

모델: claude-haiku-5-5, claude-opus-5-5
