## [2026-11-08] detect_duplicate_tags 리팩터링 (담당: 장형욱)
- **대상 모듈**: quant_analysis.py / **관련 커밋**: 24328d9 -> 8453aeb
- **초기 프롬프트(요지)**: detect_duplicate_tags의 return 값이 리스트안에 비교한 SaaS, 겹치는 태그 순서의 리스트가 있는 형태로 만들어 달라고 요청.
- **AI 생성 결과(요지)**: 별다른 변화 없이 생각하는대로 생성.
- **발견한 문제(취약점·오류·품질)**: 본인이 아닌 입장에서 코드를 봤을 때 리턴값의 형태가 직관적이지 않고, SasS 툴의 이름이 태그와 이름이 비슷한 경우
추후 LLM에 데이터가 들어갔을때 잘못 받아드릴 가능성이 있음.
- **수정 보완 내역**: 비교한 SaaS와 카테고리를 딕셔너리를 이용하여 두개의 키로 분리하고, 각각의 항목을 set으로 묶음. 모든 비교값을 리스트로 묶어 리턴값은 리스트로 형식 유지.
- **검증 및 판단 메모**: AI가 코드를 설계하더라도 가독성과 직관성은 직접 구조를 잡아줘야하므로 여렷이 만든 함수들을 하나의 흐름으로 만드는 과정에서
고려해야 할것들에 대해 더 시간을 투자하여 정하기로 함.

## [2026-11-10] detect_duplicate_tags 리팩터링 (담당: 장형욱)
- **대상 모듈**: quant_analysis.py / **관련 커밋**: 24328d9 -> 2c7594c
- **초기 프롬프트(요지)**: detect_duplicate_tags의 return 값이 리스트안에 비교한 SaaS, 겹치는 태그 순서의 리스트가 있는 형태로 만들어 달라고 요청.
- **AI 생성 결과(요지)**: catalog를 알맞는 형태로 변환한후 리스트로 만듬. 후에 반복하면서 비교하는 과정에서 리스트를 매번 set으로 변환
- **발견한 문제(취약점·오류·품질)**: 처음부터 리스트가 아닌 set으로 만들면 루프에서 매번 set으로 변환하는 시간을 단축할 수 있음
추후 LLM에 데이터가 들어갔을때 잘못 받아드릴 가능성이 있음.
- **수정 보완 내역**: 만들어진 리스트를 루프전에 한번에 set으로 변환, 루프에서 set으로 변환하는 부분을 삭제.
- **검증 및 판단 메모**: AI가 코드를 설계하더라도 가장 효율적으로 코드를 짜는 것이 아니고, 시간 복잡도를 낭비하는 부분이 있을 수 있으므로 AI로 코드를 생성한 후에는 비효율적인 부분이 있는지 항상 살펴봐야함.

## [2026-12-01] call_llm_request Claide api 연결 (담당: 장형욱)
- ai 도움 없이 코드 작성

## [2026-12-07] simulate_cost_optimization 테스트 케이스 명세 (담당: 장형욱)
- ai 도움 없이 작성

## [quant_analysis] simulate_cost_optimization - 2026-12-20, 작성자: 장형욱
- 사용 도구: GitHub Copilot Chat
- 프롬프트:
```
당신은 파이썬 백엔드 개발을 돕는 어시스턴트입니다.
SaaS 구독 비용 분석 시스템의 결과값을 바탕으로 안정형, 실속형, 미니멀형 3가지 방식으로 SaaS의 조합을 계산하고 각 조합별 월별 총비용을 계산하여 반환하는 함수를 구현해 주세요.
이 함수는 원래 있던자리에 추가됩니다. 같은 파일의 기존 함수는 절대 수정하지 마세요.

[함수 시그니처 — 변경 금지]
`simulate_cost_optimization(clean_df: pd.DataFrame, catalog: dict[str, Any], must_keep: list[str] \| None = None) -> dict[str, Any]`

[입력 명세]
clean_df: 정제된 결제 csv 데이터프레임. 다음과 같은 구조를 가짐.
|컬럼명|데이터 타입|설명|예시|
|tx_id|str|거래 ID|TX-0001|
|billing_date|date|결제일|2026-10-05|
|service_name|str|툴 이름|Figma|
|department|str|결제 부서|디자인|
|billing_cycle|str|결제 주기|월간|
|seat_count|int|결제 좌석 수|10|
|active_users|int|실사용자 수|4|
|billing_amount_krw|int|1회 결제 금액|150000|
|card_holder_pii|str|개인정보, [REDACTED]|[REDACTED]|
|monthly_cost_krw|int|월간 환산 결제 금액|150000|
catalog: SaaS 마다의 특징을 카테고리화 해 담은 딕셔너리를 모은 딕셔너리. catalog("tools")는 딕셔너리를 모은 리스트이다. 딕셔너리의 키는 다음과 같다 (catalog("tools")로써만 사용  — 변경 금지)
tool_id, service_name, aliases, category_tags, pricing_tiers (이중에 tool_id, service_name, aliases, category_tags 만 이용  — 변경 금지)
"tool_id": "figma", "service_name": "Figma", "aliases": ["피그마", "figma", "FIGMA"], "category_tags": ["design", "prototyping", "whiteboarding"]
must_keep: 무조건 포함되어야 하는 SaaS의 이름을 담은 리스트.

[출력 명세]
현재 월 비용과, 기능 태그를 잃지 않는 도구 해지·교체 조합별 월 비용·절감액을 Python으로 계산한다.
| 키 | 타입 | 내부 키 | 설명 |
| `current_monthly_cost_krw` | `int` | — | 현재 구독 중인 전체 도구의 월 비용 합계 |
| `candidate_tools` | `list[dict]` | `set_id: int`, `title: str`, `tools: list[str]`, `removed: list[str]` | 후보 조합 (3개). `title`은 `"안정형"`(겹치는 태그는 `active_users`가 많은 도구 유지) / `"실속형"`(겹치는 태그는 월 비용이 낮은 도구 유지) / `"미니멀형"`(가장 적은 SaaS로 모든 태그를 커버할 수 있는 조건) |
| `pricing_simulation` | `list[dict]` | `set_id: int`, `monthly_cost_krw: int`, `monthly_saving_krw: int` | `set_id`로 `candidate_tools`와 1:1 연결, `monthly_saving_krw = current_monthly_cost_krw - monthly_cost_krw` |

[예외·경계 방침]
- 기본적으로 clean_df에 있는 SaaS 툴들의 catalog에 매칭되는 기존의 (중복을 제외한)태그들이 조합했을때 누락되는 태그가 생기면 안된다.
- 안정형 기준은 `seat_count`가 아닌 `active_users`다.
- 실속형에서 월비용이 서로 같다면 `active_users`가 많은 경우로 한가지만 채택된다.
- 미니멀형에서 갯수가 같은 경우의수끼리는 가장 가격이 낮은 경우의 한가지만 채택된다.
- 빈 DataFrame → `0`·빈 리스트, `must_keep` 도구는 해지·교체 대상에서 제외, 카탈로그 미등록 도구는 현재 비용 유지(해지·교체 대상에서 제외)
- 조합 후에도 기존 도구들이 가진 **기능 태그(`category_tags`)가 하나도 사라지지 않아야** 후보로 인정한다.
- `tools`·`removed`는 JSON 직렬화를 위해 `set`이 아닌 `list[str]`로 반환한다.

[제약 조건]
- pandas 사용 가능. pd.read_csv에 encoding="utf-8-sig", dtype=str, keep_default_na=False 를 사용할 것
- 데이터 정제 금지: 컬럼명 변경, 타입 변환, 금액의 쉼표 제거, 날짜 변환, 중복 제거, 정렬, 결측치 처리, PII 마스킹을 하지 말 것 (정제는 다른 함수의 책임)
- 시그니처 변경 금지. 가변 기본값 인자 사용 금지
- 타입 힌트와 docstring 필수. docstring에는 Raises 항목을 포함할 것
- 함수 구현만 출력하고, 테스트 코드는 작성하지 말 것
- 필요한 import가 있으면 함수 코드와 분리해서 따로 알려 주고, 기존 import는 제거하지 말 것
- 조건이 모자라서 임의로 선택해야할때 선택을 요청해서 알려줄 것

[통과해야 할 테스트]
| 구분 | 예정 테스트 | 입력 | 기대 결과 |
| 정상 | `test_simulate_cost_optimization_builds_stable_and_value_sets` | 서로 겹치는 태그가 있는 도구 10개 + 카탈로그 | `"안정형"`은 `active_users`가 많은 도구 유지(예: Notion 유지, ClickUp 해지), `"실속형"`은 월 비용이 낮은 도구 유지, 조합 후 기능 태그 손실 0개,   `"미니멀형"`은 조합이 SaaS 갯수가 최소가 맞는지 검증 |
| 정상 | `test_simulate_cost_optimization_saving_matches_set_id` | 위와 같은 입력 | `pricing_simulation`과 `candidate_tools`의 `set_id` 1:1 일치, `monthly_saving_krw = current_monthly_cost_krw - monthly_cost_krw` |
| 경계 | `test_simulate_cost_optimization_empty_df_returns_zero` | 빈 DataFrame | `current_monthly_cost_krw = 0`, `candidate_tools`·`pricing_simulation` 빈 리스트 |
| 예외 | `test_simulate_cost_optimization_keeps_must_keep_and_uncataloged_tools` | `must_keep=["Slack"]`, 카탈로그 미등록 도구 포함 | `must_keep` 도구와 미등록 도구는 `removed`에 없음, 미등록 도구 비용은 현재 비용에 그대로 포함 |

```
- 생성 코드 위치: 커밋 66a3dd3
- 코드 리딩에서 발견한 결함:

    1) 기존의 3가지 방식이던 실속형, 안정형, 미니멀형을 금액 최소형,중복통합형, 좌석 정리형으로 변경하였다. 미니멀형은 안정형과 결과가 비슷하여 제외하고, 유휴 좌석수만 정리하는 좌석 정리형을 추가하였다.

- 수정 내역: 커밋 a20ae13
- 테스트 결과: pytest 12 passed