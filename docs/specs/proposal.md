# 이벤트 페이지 디자인 파일 생성을 규칙으로 검증하는 AI 에이전트 도구 제안

> - **제안:** 디자인 규칙을 코드로 옮기고, 요청이나 시안을 그 규칙에 맞고 FE와 합의된 어휘의 디자인 파일로 바꾸는 AI 에이전트 도구
>   - **AS-IS:** 마케터가 슬랙 몇 줄로 요청 → 디자이너가 해석해 시안 제작 → FE 개발자가 시안을 다시 해석해 구현
>   - **TO-BE:** 마케터가 개인 에이전트에 요청 → 에이전트가 규칙 검사를 통과한 디자인 파일 생성 → 마케터가 승인 후 FE에 전달
> - **제공 방식:** 요청자가 이미 쓰는 에이전트에 검증용 MCP 서버와 생성 플레이북을 붙여 시작하고, 쌓인 추적 로그를 바탕으로 스킬이나 전용 에이전트로 고도화
> - **실증:** 핵심 구성 요소를 한 이벤트 유형의 PoC로 구현해 가상 요청 5종으로 시연하고, 호출 107건을 다시 돌려 모든 판정 일치 확인. 초안 한 페이지 49~62초, 0.30~0.34달러(Claude Opus 5.5, API 단가 기준). 시연 범위와 결과는 데모 코드에 정리: [github.com/Leo-Moooon/structured-design-harness](https://github.com/Leo-Moooon/structured-design-harness)

## 1. 문제와 목표

**문제 상황.** 연말 결산, 참여형 이벤트처럼 템플릿화할 수 있는 반복 요청이 많은데도 결과물이 나오기까지 두 구간이 사람의 해석에 의존
- 기획→시안 구간: 당첨자 발표일, 경품 수량 같은 필수 정보가 자주 빠져 메시지가 여러 번 오감. "경품이 있으면 참여 안내와 유의사항", "1위는 크게, 나머지는 그리드" 같은 조합 규칙이 문서로 없어 모든 요청이 디자이너를 거치고 결과가 일정하지 않을 위험이 있음
- 시안→개발 구간: FE 작업 대부분이 이미 있는 컴포넌트의 재조립. 시안이 디자인 시스템 컴포넌트와 연결되지 않아 옮긴 코드를 우리 컴포넌트에 다시 맞춰야 함

**목표.** 요청이 반복되는 유형의 페이지 초안은 에이전트가 만들고 사람은 검토를 담당
- 산출물인 디자인 파일은 페이지 명세(JSON)로 구체화
- 요청자는 에이전트와 대화 중에 규칙 검사를 거친 생성 초안을 받고, FE 개발자는 합의된 어휘로 쓰인 페이지 명세를 받음
- 운영 지표:
  - 주 지표: 첫 초안 확정률. 요청자가 첫 초안을 수정 없이 승인한 비율이며, 승인 없이 끝난 세션과 승인 뒤 들어온 지적은 실패로 셈
  - 보조 지표: 규칙별 위반률, 통과까지의 검사 횟수
  - 가드레일 지표: 근거 없는 사실 값이나 위반이 남은 확정본 0건

**설계 전제.** 페이지를 하나씩 만들고 여러 번 고치는 작업이라 에이전트가 대화 중에 부르는 도구 모음으로 설계. 처리량보다 한 턴의 정확성과 응답 속도를 우선함

## 2. 제안

**핵심 결정.** 규칙 준수와 사실 값은 코드가 확인하고, 에이전트는 그 범위 안에서 해석과 선택을 맡음
1. 규칙의 코드화: 디자이너가 정한 조합 규칙을 유형별 스펙과 불변식 코드로 옮김. 디자인 시스템에 이미 있는 템플릿이 출발점
2. 판정 분리: 에이전트는 사실 추출, 컴포넌트 선택, 문구 작성을 맡고, 규칙 준수는 결정론적 검증기가 판정
3. 근거 있는 사실만 반영: 날짜·수량 같은 사실은 요청 원문에 근거가 있는 값만 페이지에 들어감

**주요 용어.**

| 용어 | 뜻 |
|---|---|
| 스펙 | 반복 유형의 템플릿을 DSL로 표현한 선언 파일. 섹션 구성과 순서, 쓸 수 있는 블록, 필수 필드를 정함 |
| 불변식 | 모든 유형에 공통인 규칙을 담은 코드 |
| 요청서 | 에이전트가 요청 원문을 정해진 필드로 정리한 문서. 값마다 요청자가 쓴 구절을 근거로 첨부 |
| 페이지 명세 | 디자인 시스템의 컴포넌트와 토큰으로만 이뤄진 구조 문서(JSON DSL). 특정 디자인 툴에 묶이지 않는 원본이고, 사실 값은 요청서 필드를 참조. HTML 미리보기가 기준 화면 |

**에이전트와 코드의 역할 분담.** 규칙으로 정할 수 있는 일, 픽셀 계산, 툴 조작은 코드가 맡음

| 작업 | 에이전트 | 코드 |
|---|---|---|
| 페이지 구성과 배치 | 스펙과 디자인 시스템이 허용한 섹션, 컴포넌트, 배치 어휘 값 선택과 문구 작성 | 필수 섹션과 순서, 토큰 밖 값, 불변식 검사. 픽셀은 렌더러가 계산 |
| 도서 목록 | 데이터 소스와 조건 선택 | 조건 검사. 실제 목록은 도서 데이터를 조회해 채움 |
| 시안 이미지 | 구성, 배치, 문구 의도 해석 | 토큰·스펙 검사. 이미지 속 날짜·수량은 근거로 인정하지 않음 |

## 3. 기술 설계

**시스템 컨텍스트.** 시스템은 LLM을 부르지 않고, 요청자의 에이전트가 시스템의 도구를 부름. 모든 도구 호출은 추적 로그에 기록

<figure class="diagram">
<svg viewBox="0 0 720 228" xmlns="http://www.w3.org/2000/svg" font-family="Apple SD Gothic Neo, Noto Sans KR, sans-serif" role="img" aria-label="시스템 컨텍스트">
<style>.box{fill:#f5f7fb;stroke:#9aa4b2;stroke-width:1.2}.ext{fill:#eeeeee;stroke:#999;stroke-width:1.1;stroke-dasharray:4 3}.core{fill:#e8f0fb;stroke:#5b7fb5;stroke-width:1.4}.b{font-size:12px;font-weight:700;fill:#1d1d1f}.t{font-size:13.5px;font-weight:700;fill:#1d1d1f}.s{font-size:10.5px;fill:#333}.lbl{font-size:10px;fill:#444;paint-order:stroke;stroke:#fff;stroke-width:3px}.ln{fill:none;stroke:#555;stroke-width:1.2}</style>
<defs><marker id="c1" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#555"/></marker></defs>
<rect class="box" x="10" y="10" width="150" height="40" rx="6"/><text class="b" x="85" y="27" text-anchor="middle">요청자 + 에이전트</text><text class="s" x="85" y="42" text-anchor="middle">마케터, MD</text>
<rect class="box" x="10" y="66" width="150" height="40" rx="6"/><text class="b" x="85" y="83" text-anchor="middle">디자이너</text><text class="s" x="85" y="98" text-anchor="middle">도메인 전문가</text>
<rect class="box" x="10" y="122" width="150" height="40" rx="6"/><text class="b" x="85" y="139" text-anchor="middle">FE 개발자</text><text class="s" x="85" y="154" text-anchor="middle">명세 반영, 배포 승인</text>
<rect class="box" x="10" y="178" width="150" height="40" rx="6"/><text class="b" x="85" y="195" text-anchor="middle">AI 엔지니어</text><text class="s" x="85" y="210" text-anchor="middle">이 시스템 운영</text>
<rect class="ext" x="560" y="40" width="150" height="40" rx="6"/><text class="b" x="635" y="57" text-anchor="middle">도서 데이터</text><text class="s" x="635" y="72" text-anchor="middle">도서, 독서 통계</text>
<rect class="ext" x="560" y="96" width="150" height="40" rx="6"/><text class="b" x="635" y="113" text-anchor="middle">Figma</text><text class="s" x="635" y="128" text-anchor="middle">디자인 라이브러리</text>
<rect class="ext" x="560" y="152" width="150" height="40" rx="6"/><text class="b" x="635" y="169" text-anchor="middle">코드 저장소</text><text class="s" x="635" y="184" text-anchor="middle">FE 페이지 코드</text>
<rect class="core" x="280" y="8" width="160" height="212" rx="8"/>
<text class="t" x="360" y="72" text-anchor="middle">이벤트 페이지</text>
<text class="t" x="360" y="90" text-anchor="middle">검증 시스템</text>
<text class="s" x="360" y="116" text-anchor="middle">MCP 서버, HTTP API</text>
<text class="s" x="360" y="133" text-anchor="middle">규칙, 검증, 패치</text>
<text class="s" x="360" y="150" text-anchor="middle">생성 플레이북, 미리보기</text>
<text class="s" x="360" y="167" text-anchor="middle">추적 로그</text>
<text class="s" x="360" y="184" text-anchor="middle">세션 저장소(DB)</text>
<path class="ln" d="M162,30 H278" marker-start="url(#c1)" marker-end="url(#c1)"/><text class="lbl" x="220" y="24" text-anchor="middle">메시지 기록 훅</text><text class="lbl" x="220" y="44" text-anchor="middle">MCP: 도구 호출</text>
<path class="ln" d="M162,86 H278" marker-start="url(#c1)" marker-end="url(#c1)"/><text class="lbl" x="220" y="80" text-anchor="middle">규칙 결정, 후보 승인</text>
<path class="ln" d="M162,142 H278" marker-start="url(#c1)" marker-end="url(#c1)"/><text class="lbl" x="220" y="136" text-anchor="middle">어휘 합의, 기준 화면</text>
<path class="ln" d="M162,198 H278" marker-end="url(#c1)"/><text class="lbl" x="220" y="192" text-anchor="middle">규칙, 스펙 반영</text>
<path class="ln" d="M442,60 H558" marker-start="url(#c1)" marker-end="url(#c1)"/><text class="lbl" x="500" y="54" text-anchor="middle">읽기 전용 조회</text>
<path class="ln" stroke-dasharray="4 3" d="M442,116 H558" marker-start="url(#c1)"/><text class="lbl" x="500" y="110" text-anchor="middle">후속: 시안 읽기</text>
<path class="ln" stroke-dasharray="4 3" d="M442,172 H558" marker-end="url(#c1)"/><text class="lbl" x="500" y="166" text-anchor="middle">후속: 규약 합의 시 PR</text>
</svg>
<figcaption style="font-size:8.5pt;color:#555;text-align:center;margin-top:4px">그림 1. 왼쪽은 이해관계자, 오른쪽은 외부 시스템. MVP(1단계) 기준이며 점선은 후속 고도화에서 생기는 연결</figcaption>
</figure>

**요청 한 건의 흐름.** 반복 여부, 대화, 문구 후보 제시는 에이전트가 판단하고, 시스템은 판정과 기록만 함

<figure class="diagram">
<svg viewBox="0 0 720 218" xmlns="http://www.w3.org/2000/svg" font-family="Apple SD Gothic Neo, Noto Sans KR, sans-serif" role="img" aria-label="요청 한 건의 흐름">
<style>.box{fill:#f5f7fb;stroke:#9aa4b2;stroke-width:1.2}.b{font-size:12px;font-weight:700;fill:#1d1d1f}.a{font-size:9.5px;fill:#5b7fb5}.s{font-size:10px;fill:#333}.lbl{font-size:10px;fill:#444;paint-order:stroke;stroke:#fff;stroke-width:3px}.ln{fill:none;stroke:#555;stroke-width:1.2}</style>
<defs><marker id="f2" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#555"/></marker></defs>
<rect class="box" x="10" y="8" width="210" height="62" rx="6"/><text class="b" x="20" y="28">① 요청</text><text class="a" x="210" y="28" text-anchor="end">요청자 → 에이전트</text><text class="s" x="20" y="47">메시지 기록 훅이 원문을 먼저 기록</text><text class="s" x="20" y="62">에이전트는 세션 ID와 턴 번호를 받음</text>
<rect class="box" x="255" y="8" width="210" height="62" rx="6"/><text class="b" x="265" y="28">② 요청서 작성</text><text class="a" x="455" y="28" text-anchor="end">에이전트 → 시스템</text><text class="s" x="265" y="47">값마다 턴 번호와 근거 구절 첨부</text><text class="s" x="265" y="62">빈 필수 필드는 요청자에게 재질문</text>
<rect class="box" x="500" y="8" width="210" height="62" rx="6"/><text class="b" x="510" y="28">③ 페이지 명세 작성</text><text class="a" x="700" y="28" text-anchor="end">에이전트 → 시스템</text><text class="s" x="510" y="47">규칙을 조회해 작성, 검증기가 판정</text><text class="s" x="510" y="62">위반이면 고쳐 다시 검사</text>
<rect class="box" x="500" y="122" width="210" height="62" rx="6"/><text class="b" x="510" y="142">④ 미리보기</text><text class="a" x="700" y="142" text-anchor="end">시스템 → 요청자</text><text class="s" x="510" y="161">명세를 그리고 남은 위반도 알림</text><text class="s" x="510" y="176">요청자는 보고 말로 고침</text>
<rect class="box" x="255" y="122" width="210" height="62" rx="6"/><text class="b" x="265" y="142">⑤ 수정</text><text class="a" x="455" y="142" text-anchor="end">에이전트 → 시스템</text><text class="s" x="265" y="161">범위 지정 패치로만 수정</text><text class="s" x="265" y="176">범위 밖 변경, 새 위반은 전체 거부</text>
<rect class="box" x="10" y="122" width="210" height="62" rx="6"/><text class="b" x="20" y="142">⑥ 승인</text><text class="a" x="210" y="142" text-anchor="end">요청자 → 에이전트</text><text class="s" x="20" y="161">정해진 승인 문구를 훅이 처리</text><text class="s" x="20" y="176">통과한 명세만 승인, 승인되면 잠김</text>
<path class="ln" d="M222,39 H253" marker-end="url(#f2)"/><path class="ln" d="M467,39 H498" marker-end="url(#f2)"/><path class="ln" d="M660,72 V120" marker-end="url(#f2)"/><text class="lbl" x="666" y="100">통과</text><path class="ln" d="M498,153 H467" marker-end="url(#f2)"/><path class="ln" d="M560,122 V100 H115 V120" marker-end="url(#f2)"/><text class="lbl" x="337" y="94" text-anchor="middle">고칠 것이 없으면 승인</text><path class="ln" d="M360,184 V200 H605 V186" marker-end="url(#f2)"/><text class="lbl" x="482" y="214" text-anchor="middle">통과하면 다시 미리보기</text>
</svg>
<figcaption style="font-size:8.5pt;color:#555;text-align:center;margin-top:4px">그림 2. 요청 한 건의 흐름. 오른쪽 위 꼬리표는 누가 누구에게 보내는지</figcaption>
</figure>

- 메시지 기록 훅: 요청자는 자기 에이전트에게만 말하고, 그 클라이언트의 훅이 에이전트보다 먼저 실행돼 원문을 기록(예: Claude Code의 UserPromptSubmit 훅). 요청자가 슬래시 명령(/event-page)으로 시작한 대화만 기록. 명령 뒤 요청이 0번 턴이라 세션 열기도 훅이 맡고, 이후 답, 승인, 붙여 넣은 디자이너 검토, 승인 뒤 지적을 턴으로 기록
- 권한: 행위자는 요청 본문 값이 아니라 들어온 경로로 구분. 턴 기록과 승인은 훅 경로로만 열고, 에이전트는 MCP 서버로 조회, 검사, 패치, 미리보기만 함
- 반복과 멈춤: 검사는 밀리초 단위라 횟수 제한 없이 저장 전에도 검사만 해 볼 수 있음. 같은 위반이 반복되거나 위반 수가 줄지 않으면 멈추고 남은 위반을 알리도록 안내
- 수정 사유: 미리보기 뒤 수정은 해석 오류, 검토 지적, 요청 변경 중 하나와 그 근거인 요청자 턴의 구절을 함께 기록

**구성 요소.** 규칙과 요청서가 판정 기준이 되고, 검증기와 패치가 그 기준을 지키게 하며, 기록으로 판정을 다시 낼 수 있게 함

| 구성 요소 | 목적 | 코드가 강제하는 것 |
|---|---|---|
| 규칙 3단 구성 | 에이전트가 고를 수 있는 값을 미리 정함 | 디자인 시스템, 유형별 스펙, 불변식의 세 층. 버튼 동작과 도서 데이터 조건은 카탈로그에 등록된 값으로, 배치는 열 수·접기·강조 같은 배치 어휘 값으로만 허용 |
| 근거 기반 요청서 | 자연어 요청을 원문과 대조할 수 있는 필드로 정리 | 근거 구절이 그 턴에 그대로 있는지, 구절을 날짜나 수로 바꾼 값이 요청서 값과 같은지 확인. 원문은 훅이 먼저 기록하고, 에이전트용 MCP 서버에는 원문 기록 도구가 없음 |
| 검증기 | 페이지 명세가 규칙을 지키는지 판정하고 고칠 곳을 알림 | 스키마 통과 뒤 스펙, 불변식, 카탈로그, 사실 위반을 한 번에 반환. 위반마다 규칙 ID, 경로, 요청자용 메시지, 에이전트용 수정 방향 |
| 범위 지정 패치 | 선언한 범위 밖은 바뀌지 않게 함 | 에이전트가 블록, 섹션, 필드 단위로 범위를 밝힘. 범위 밖 변경이나 새 위반이 하나라도 생기면 패치 전체를 거부하고 원본 유지. 검증기가 위반으로 지목한 경로만 범위 밖이라도 허용 |
| 기록과 재현 | 모든 판정을 나중에 그대로 다시 냄 | 호출마다 입력, 출력, 위반, 규칙 버전, 세션 상태 버전을 기록하고, 형식이 틀려 거부된 호출도 남김. 규칙 버전은 스펙 내용과 검사 코드의 해시. 검증기가 결정론적이라 같은 규칙 버전에 동일한 입력을 넣으면 같은 판정이 나옴 |

**요청서, 페이지 명세, 위반 예시.** 예시 요청(연재 작품 TOP 100과 경품 이벤트)의 요청서와 페이지 명세(축약), 여기서 발표일 항목이 빠졌을 때의 위반
- 사실 값은 `{"$brief": "period"}`나 문구 속 `{{필드}}`로 요청서 필드를 참조
- 순위 블록에는 순위 범위만 두고, 책은 요청서의 조회 조건으로 도서 데이터를 조회해 채움. 도서 목록은 LLM 출력에 넣지 않음

```json
{"event_type": "ranking_with_participation", "title": "연재 작품 TOP 100",
 "period": {"start": "2026-11-23", "end": "2026-12-20"}, "announce_date": "2026-12-29",
 "prizes": [{"name": "케이크 쿠폰", "winners": 5, "condition": "5개 이상 추천"}],
 "book_query": {"source": "serial_ranking", "limit": 100, "metric": "recommendations",
                "freeze_date": "2026-12-20"},
 "evidence": {"announce_date": {"turn": 0, "quote": "발표 12/29"},
              "prizes[0].winners": {"turn": 0, "quote": "케이크 쿠폰 5명"},
              "book_query.freeze_date": {"turn": 1, "quote": "12/20 마감 시점"}}}
```

```json
{"event_type": "ranking_with_participation", "title": "연재 작품 TOP 100",
 "hero": {"title": "연재 작품 TOP 100", "image": "hero/placeholder.png"},
 "sections": [
  {"role": "ranking", "background": "section_bluegray", "blocks": [
    {"type": "rank_feature", "rank": 1, "emphasis": "strong"},
    {"type": "rank_grid", "first_rank": 2, "last_rank": 10, "columns": 3},
    {"type": "rank_list", "first_rank": 11, "last_rank": 100, "layout": "collapse"}]},
  {"role": "event", "background": "section_beige", "blocks": [
    {"type": "info_list", "items": [{"label": "참여 기간", "value": {"$brief": "period"}}]},
    {"type": "prize_card", "prize": {"$brief": "prizes[0]"}}]}]}
```

```json
{"rule": "PRIZE_REQUIRES_PARTICIPATION_INFO", "path": "$.sections[1].blocks[0].items",
 "message": "경품이 있는 페이지에 참여 안내 항목이 없습니다: 당첨자 발표",
 "hint": "info_list에 빠진 라벨의 항목을 추가하고, 값은 브리프 칸을 참조하세요 (예: {\"$brief\": \"announce_date\"})."}
```

**아키텍처.** 판정 로직은 입출력이 없는 도메인 계층에 두고, 바깥 계층은 이를 감싸는 얇은 어댑터로 둠. 상태는 DB 한 곳에만 두고 나머지 계층은 요청 사이에 아무것도 들고 있지 않음. 저장과 통신을 판정에서 떼어 내야 판정을 그대로 재현할 수 있기 때문

| 계층 | 역할 | 위치 |
|---|---|---|
| MCP 서버 | 에이전트에 도구를 노출하고 호출을 HTTP API로 그대로 넘김 | 요청자 컴퓨터의 플러그인(메시지 기록 훅과 함께) |
| HTTP API | 세션 관리, 들어온 경로로 행위자 구분, 추적 로그 기록 | 사내 서버 |
| 도메인 | 요청서와 페이지 명세 검사, 패치 적용. 같은 입력에 같은 출력 | 사내 서버 |
| 어댑터 | 스펙 파일, 세션 저장소(DB), HTML 렌더러, 도서 데이터 조회 | 사내 서버 |

- 호출 하나의 흐름: MCP 서버 → HTTP API가 행위자를 확인하고 세션 상태를 불러옴 → 도메인이 판정 → 상태를 저장하고 상태 버전과 체크포인트 기록 → 추적 로그에 남기고 응답
- 세션 상태와 종료: 턴, 요청서와 페이지 명세의 버전 목록, 승인 기록, 데이터 스냅숏을 한 객체로 두고, 검증을 거친 도구 호출로만 바꿈. 승인으로 명세가 잠기고, 정해진 기간(예: 7일) 동안 호출이 없으면 미확정 종료로 닫아 주 지표에서 실패로 셈
- 저장과 확장: 세션 ID를 키로 현재 상태, 상태 버전별 체크포인트, 추가만 하는 추적 로그를 DB에 저장. 직전 상태 버전을 확인하고 저장해 동시 수정을 막고, HTTP API 인스턴스는 상태 없이 늘림
- 인증: 플러그인 설치 때 요청자별로 훅용과 MCP 서버용 토큰을 따로 발급

**FE 전달.** 대화로 만든 페이지 명세를 FE와 합의된 어휘로 넘겨, 시안→개발 구간에서 사람의 재해석을 최소화함
- FE 전달: FE가 받는 산출물은 확정된 페이지 명세와 미리보기. MVP에서는 FE가 합의된 어휘대로 직접 조립하고, 반복되는 조립은 2단계에서 FE가 관리하는 렌더러로 옮김
- 공통 기준: 배치 어휘마다 CSS 대응을 FE와 합의. 후속 Figma 입력도 같은 어휘에 오토레이아웃 대응을 정해 같은 기준을 따름

**운영과 평가.** 운영 모니터링은 실제 세션을 상시로 보고, 변경 평가는 무언가를 바꿀 때 전후를 같은 평가용 요청 세트로 비교함

| 구분 | 운영 모니터링 | 변경 평가 |
|---|---|---|
| 시점 | 상시 | 도구 설명, 위반의 수정 방향, 플레이북 같은 프롬프트와 모델, 스펙, 불변식을 바꿀 때마다 |
| 대상 | 실제 세션. 이벤트 유형별, 프롬프트 버전별, 플러그인이 보내는 클라이언트와 모델 정보별로 나눠 봄 | 평가용 요청 세트로 전후 짝 비교. MVP에서는 모델을 시스템이 정하지 않으므로 구성을 고정한 기준 에이전트로 돌림 |
| 주 지표 | 첫 초안 확정률. 요청 내용이 바뀐 세션을 분모에서 뺀 값과 빼기 전 값을 함께 봄 | 생성 중 검증기가 보지 않는 화면 결함과 디자이너 블라인드 선호. 화면 결함은 헤드리스 브라우저로 잰 텍스트 넘침, 요소 겹침, 대비 |
| 보조 지표 | 규칙별 위반률, 수정 사유별 비율, 통과까지의 검사 횟수, 진전 없이 멈춘 비율, 거절률, 재질문 비율, 지연, 보고된 토큰 수로 추정한 비용 | 생성 중 통과율. 에이전트가 같은 검증기를 보며 고친 결과라 품질보다 수렴을 보여 줌 |
| 가드레일 지표 | 근거 없는 사실 값이나 위반이 남은 확정본 0건. 확정본 표본 감사로 확인 | 원문과 다른 사실 값. 생성 중에도 막지만 다시 잼 |

- 짝 비교를 쓰는 이유: 페이지 수가 적고 참여율은 경품과 시기의 영향이 커서 사용자 대상 A/B로는 검정력이 나오지 않음
- 통계: 결함 여부는 McNemar 정확 검정. 두 구성의 결과가 갈리는 짝이 20%이고 그중 3/4이 한쪽에 몰린다고 가정하면 유의수준 5%와 검정력 80%에 요청 약 150건 필요
- 세트 구성: dev와 holdout으로 분리. 원래 요청이 모이기 전에는 변형 세트로 방향만 보고, 채택 판정은 원래 요청으로만 함

## 4. 서비스 제공 방식

**사용 흐름.** 요청자는 평소 쓰는 에이전트와 대화하며 요청부터 승인까지 진행하고, 디자이너 검토는 세션 밖 절차로 둠
- 거절: 규칙과 충돌하는 요청(빨간 배경, 유의사항 삭제)은 거절하고 쓸 수 있는 대안 제시
- 전달: 승인 뒤 확정된 페이지 명세와 미리보기를 평소 방식으로 FE에 전달. 디자이너 검토는 필요할 때 받고, 지적은 원문 그대로 붙여 넣어 전달

**역할별 운영과 이의 처리.** 세션 밖에서 디자이너는 규칙의 내용, AI 엔지니어는 규칙의 구현, FE 개발자는 명세 반영을 맡음. 요청자가 결과에 이의를 제기하면 AI 엔지니어가 세션의 입력을 다시 넣어 판정을 재현하고, 실패 유형별 담당자에게 넘김

| 역할 | 평소 하는 일 | 넘겨받는 이의 |
|---|---|---|
| 디자이너 | 도메인 전문가로서 규칙 내용을 정하고, 전달된 검토에서 모인 규칙 후보 승인. 확정본 표본 감사로 운영 품질 확인 | 과하게 막은 규칙, 디자인 시스템에 없는 요소 |
| AI 엔지니어 | 승인된 규칙을 스펙과 불변식 코드로 옮김. 규칙마다 지킨 예시와 어긴 예시를 회귀 테스트로 남기고, 전후 짝 비교를 통과해야 반영 | 요청서 작성 오류, 진전 없이 멈춘 건. 정상 거절이면 요청자에게 대안 안내 |
| FE 개발자 | 디자인 시스템과 동작 카탈로그를 기준으로 명세의 어휘를 합의. 받은 명세를 어휘대로 조립해 반영하고 배포 승인. 2단계부터 렌더러 관리 | 디자인 시스템에 없는 요소 |

**단계별 도입.** 검증 시스템과 생성 플레이북으로 시작하고, 쌓인 추적 로그가 조건을 충족하면 생성 시스템으로 나아감

| 단계 | 제공 방식 | 다음 단계로 넘어가는 조건 |
|---|---|---|
| 1. MVP: 검증 시스템과 생성 플레이북 | 요청자가 쓰는 범용 에이전트에 MCP 서버, 메시지 기록 훅, 생성 플레이북을 묶은 플러그인 설치. 플레이북은 유형별 스펙에 담긴 생성 순서와 예시 출력. 요청 원문, 성공한 호출 순서, 실패 유형, 수정 사유 수집 | 추적 로그로 만든 유형별 전용 구성이 같은 평가용 요청 세트에서 결함이 더 많지 않음 |
| 2. 생성 시스템으로 고도화 | 쌓인 추적 로그와 투자 대비 효과에 따라 유형마다 결정. 플레이북을 담은 스킬로 충분하면 스킬로, 아니면 도메인 에이전트로 만들어 에이전트 간 호출(A2A)로 연결. Figma 시안 입력과 FE 렌더러로 시안→개발 구간 자동화 | FE가 명세를 수정 없이 반영한 비율이 목표치 이상 |
| 3. 비개발 직군이 끝까지 진행 | FE 렌더러가 명세를 바로 화면으로 만들어 FE 개발자는 배포 승인만. 디자이너 표본 감사 비율 축소 | - |

- Figma 입력(2단계): 디자인 시스템 라이브러리로 만든 시안만 LLM 없이 페이지 명세로 매핑하고, 시안 속 텍스트는 디자이너가 쓴 원문이라 기록해 근거로 씀. 라이브러리 사용 여부와 Figma 플랜(토큰 변수 REST API는 Enterprise 전용)은 도입 전에 확인
- 단계와 별개인 선택지: FE가 원하면 명세에서 컴포넌트 조립 코드 생성, Figma로 내보내기(새 파일로만), 위치 규약이 정해지면 PR

## 5. 판단과 트레이드오프

**주요 결정의 득실.** 결정마다 장단점과 다시 판단할 조건

| 결정 | 장점 | 단점 | 재검토 조건 |
|---|---|---|---|
| 판정을 에이전트에서 분리 | 판정 재현, 모델을 바꿔도 같은 규칙 | 디자이너 판단을 스펙과 코드로 옮기는 비용. 규칙 밖 요청은 거절 | 반복 유형이 적어 페이지마다 새 구성이 필요한 경우 |
| 근거 있는 사실만 반영 | 원문에 근거 없는 사실 값을 코드로 거름 | 재질문 증가. 필드 없는 사실(선착순 인원, 시각)은 문구에 못 씀 | 재질문이 요청자 이탈로 이어지는 경우 |
| 요청자 에이전트에 도구로 제공 | 쓰던 에이전트 그대로 사용, LLM 비용과 지연은 시스템 밖 | 모델과 프롬프트 일부를 통제하지 못함. 메시지 기록 훅을 지원하는 클라이언트 필요 | 범용 에이전트 탓 결함이 반복되는 유형. 그 유형부터 전용 구성으로 전환 |
| 디자이너 검토를 세션 밖에 둠 | 디자이너 쪽 변경 없이 도입, 주 지표를 첫날부터 측정 | 확정본의 검토 여부를 보장하지 못함 | 확정 뒤 지적이 잦은 경우 |

**검토한 대안.** 단독으로는 채택하지 않음
- Figma 시안과 FE 코드 변환 플러그인: 시안→개발 구간만 줄고 기획→시안 구간의 해석은 그대로
- 선택지 없는 고정 템플릿: 일관성은 높지만 배치 선택마다 템플릿이 필요해 그 수가 선택지 조합만큼 늘어남
- 이미지 생성이나 Figma 직접 조작: 출력이 픽셀이나 툴의 노드 구조에 묶여 검증과 재현이 어려움

**선행 사례 비교.** 카탈로그 기반 생성 방향은 Google A2UI, Vercel json-render와 같음. 판정과 수정을 코드가 맡는 점(DesignRepair는 LLM이 맡음), 사실 값마다 원문 근거를 요구하는 점이 다르고, 후자는 공개 사례를 찾지 못함

**한계와 리스크.** 코드가 판정하는 범위는 구조와 사실 값까지. 값의 문맥과 숫자 없는 주장은 사람의 검토와 확정본 표본 감사에 남음
- 문맥 오류: 시연에서 에이전트가 요청자가 말하지 않은 에어팟 발송일을 기존 발송일 값으로 채웠고, 값에 근거가 있어 검사를 통과함. 후속으로 문장이 가리키는 경품의 사실 필드와 대조하는 검사 추가
- 미구현·미측정: 수정 사유 기록, DB, 토큰 인증은 설계 단계. 첫 초안 확정률은 한 유형의 시범 운영에서 처음 측정
- 프롬프트 인젝션: 규칙과 판정이 모델 밖에 있어 원문 속 지시로 바뀌지 않음. 규칙 안의 잘못된 선택은 요청자가 확인
- 개인정보와 권한: 원문의 연락처는 저장 전에 가림. 훅 토큰을 읽을 수 있는 에이전트 구성에서는 경로 구분이 깨짐
