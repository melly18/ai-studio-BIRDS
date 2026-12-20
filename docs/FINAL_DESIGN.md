# 🦅 BIRDS 최종 상세 설계 문서 (Final Detailed Design Document)

- **프로젝트명**: BIRDS — 스타트업 업무 프로세스 기반 SaaS 정밀 감사 및 추천 AI 솔루션
- **작성 기준**: 14주차 최종 상세 설계 문서 v2.0 (13주차 실제 Claude API 연동 배포본 + 14주차 팝업 객관식 설문·Prompt Caching·`billing_summary` 반영 기준)
- **배포 URL**: https://birds-stackfit.streamlit.app/
- **문서 상태**: Final (v2.0, 12/03 대면 설계 리뷰 피드백 및 12/07 코드 실행 검증 반영 완료)

---

## 1장. 문제 정의서 최종본

### 1-1. 대상 사용자 · 문제 · 해결 방식 (한 문장 정의)

> **"부서별 법인카드 SaaS 구독의 유휴 좌석 누수와 기능 중복 결제를 파악하지 못하는 5~50인 중소 스타트업 경영지원·운영 담당자가, 결제 내역 CSV 업로드와 업무 맥락 기반 AI 역질문 한 번으로 월간 낭비 비용을 즉시 식별하고 카탈로그 기반의 현실적인 도구 최적화·절감 근거를 확보하게 한다."**

- **기존 ERP 대비 포지셔닝**: 세금계산서·전표 등 사후 재무 기록(System of Record)에 머무는 기존 ERP와 달리, 실제 업무 프로세스(P1~P5)와 결제 데이터를 결합해 **SaaS 운영 사각지대의 비용 누수를 탐지·최적화(System of Intelligence)**하는 데 집중한다.
- **기대 이득**: 전담 IT·구매 인력이 없는 스타트업도 복잡한 카드사·ERP 연동 없이 CSV 한 장으로 ① 미사용 유휴 좌석·중복 구독 비용을 정량 파악하고 ② 업무 맥락에 맞는 3종 최적화 시나리오와 결재용 근거를 즉시 확보할 수 있다.

---

### 1-2. 7주차 설계 문서(V1) 대비 주요 변경 이력

한 학기 동안의 **8주차 서면 피드백**, **12주차 교차 테스트 피드백**, **13주차 실제 Claude API 통합 검증**, **14주차 대면 설계 리뷰(12/03)**를 거치며 설계를 현실화한 변경 이력은 다음과 같다.

| 구분 | 7주차 설계(V1) | 14주차 최종 설계(V2) | 변경 근거 (피드백 · 리스크 · 검증 결과) |
| :--- | :--- | :--- | :--- |
| **데이터 수집 방식** | 법인카드사·ERP·개별 SaaS 실시간 연동 구상 포함 | **결제 내역 CSV 업로드** 방식으로 고정 (UTF-8/CP949 자동 복구, 필수 열 9종 안내 및 템플릿 제공) | **[8주차 서면 피드백 · 12주차 교차 테스트]** OAuth·보안 심사·법적 리스크가 크고 학기 내 검증 불가. CSV 업로드 + CP949 경고·파일 교체 시 필터 리셋·필수 열/0행/10만 행(`app.py`) 방어로 통합 리스크 차단 |
| **LLM 연동 및 장애 방어** | 모의(Mock) 응답 기반 설계, 정상 경로 위주 | **실제 Claude API(`USE_MOCK=false`)** 연동 + 연결 5초/응답 60초 타임아웃(SDK `max_retries=0`)·`_call_with_retry()` 최초 1회 + 1초 대기 후 **1회 재시도(`max_retries=2`)**·파싱 실패 1회 재요청·`다시 시도` UX | **[13주차 통합 검증]** SDK 기본 10분 대기 및 네트워크 단절 시 멈춤 현상 발견 → 타임아웃 단축, 재시도 단일 계층 일원화, 예외별 사용자 안내(Traceback 비노출) 반영 |
| **LLM 입력 데이터 및 보안** | 원시 데이터 기반 분석 가능성 열어둠 | Python 집계 요약(`seat_leakage`, `duplicate_tags`, 초압축 `billing_summary`)만 전송 + **`card_holder_pii` 완전 제거(`_strip_pii`)** + `<<<USER_DATA>>>` 기반 `system`/`user` 분리 및 UI 미리보기 제공 | **[13주차 보안 감사 · 14주차 고도화]** 토큰 비용 폭증 방지, PII 외부 전송 원천 차단(미리보기=실전송 100% 일치), LLM 수치 계산 환각 방지(계산은 Python 전담) |
| **업무 맥락 수집 UX** | 1문 1답 자유 텍스트 대화형 챗봇 | **1라운드 P1~P5 고정 객관식(0토큰) + 팝업(`@st.dialog`) 객관식/기타 배치 설문** + `slot_schema.json` Prompt Caching(`ephemeral`) 적용 | **[13주차 실테스트 · 14주차 구현 완료]** 다회차 텍스트 대화의 토큰 소모·사용자 피로도와 내부 코드(`P1~P5`, `C-01`) 노출 문제 해결 → 0토큰 1라운드 + 객관식 배치·캐싱(2회차 이후 약 6,790~6,803토큰 캐시 재사용)으로 압축 |
| **최종 추천 리포트** | LLM이 도구 추천 및 비용·적합도 생성, 상단 서술형 문단 | **30개 국내 스타트업 SaaS 카탈로그 JSON + Python 비용·절감액 계산(`simulate_cost_optimization`)** 후 LLM은 근거·장단점 서술만 담당(미산출 항목은 `"정보 없음"` 처리), **상단 요약 개조식 불릿화** | **[13주차 실테스트 · 14주차 12/03 대면 리뷰]** 13주차 실제 호출에서 `candidate_tools`·`pricing_simulation` 부재 시 환각 대신 보류하는 안전 동작 확인 → 15주차에 카탈로그 가격 시뮬레이션 연결 및 교수님 피드백(리포트 상단 개조식 + 물결표 `~` 취소선 이스케이프 1줄 패치) 반영 |

---

### 1-3. 최종 스코프 락 선언문 (Scope Lock)

BIRDS 팀은 13주차 실제 API 배포와 14주차 대면 설계 리뷰 결과를 바탕으로, 남은 2주(15주차 구현·검증, 16주차 라이브 시연) 안에 완성 및 `pytest`·E2E 검증이 가능한 범위를 아래와 같이 확정하며, **본 선언 이후 신규 기능을 추가하지 않는다.**

#### 1) MoSCoW 우선순위 분류표

| 범주 | 기능명 | 현재 상태 | 15주차 처리 및 판단 근거 (데모 가치 · 통합 리스크 · 검증 비용) |
| :---: | :--- | :---: | :--- |
| **Must 1** | **결제 CSV 정량 감사 대시보드**<br>(업로드·UTF-8/CP949 복구·부서명 정규화·PII 마스킹·유휴 좌석/중복 집계·필터링 차트·오입력 방어) | 13~14주차 완료 | **[데모 가치]** 16주차 시연의 출발점이자 비용 누수를 수치로 증명하는 핵심.<br>**[리스크/검증]** 현재 `pytest` **101 passed, 1 skipped**(수집 102건) 통과 상태 유지 및 엣지 케이스 회귀 검증. |
| **Must 2** | **업무 맥락 기반 Claude API 역질문 & 실패 방어 UX**<br>(`USE_MOCK=false`, 1라운드 P1~P5 고정 객관식 0토큰 + 팝업 객관식/기타 배치 설문, `slot_schema` Prompt Caching, `<<<USER_DATA>>>` system/user 분리, `billing_summary` 초압축, 타임아웃·재시도·PII 전송 미리보기) | 14주차 완료<br>(15주차 피드백·스키마 보강) | **[데모 가치]** 단순 표를 넘어 업무 맥락을 수집하고 장애 시 앱이 죽지 않는 방어 성숙도를 시연.<br>**[리스크/검증]** 15주차에 **리포트 상단 개조식 프롬프트 · 물결표(`~`) 취소선 이스케이프 1줄 패치 · Anthropic `output_config`(Structured Outputs) 이중 잠금**만 보강. |
| **Must 3** | **카탈로그 기반 SaaS 추천 후보 세트 & 절감액 시뮬레이션 리포트**<br>(국내 스타트업 30개 SaaS 카탈로그 JSON + `simulate_cost_optimization()` Python 비용·절감액 계산 → LLM 추천 카드 렌더링) | 14주차 선설계<br>→ **15주차 완성** | **[데모 가치]** 14주차까지 `"정보 없음"`으로 처리되던 월 예상 절감액을 Python 계산 근거와 함께 완성해 6단계 E2E 파이프라인 완주.<br>**[리스크/검증]** 기존 카탈로그 JSON + `quant_analysis.py` 확장이라 신규 기술 리스크가 없으며, 정상·경계·예외 단위 테스트 4건 명세 완료. |
| **Should** | **`st.data_editor` 기반 부서별 도구·Must-Keep·숙련도 체크표** 및 계약 주의사항(`contract_warnings`) 안내 | 아이디어 / 보류 | Must 3개 검증 완료 후 여유 시간에만 착수. 없어도 시연 핵심 흐름(누수 진단 → 추천·절감액)에 지장 없음. |
| **Should** | **통합 테스트 Mock/Real 분리 정비** (`test_integration.py`의 `USE_MOCK=false` 시 실패 1건 정리 및 `load_static_json` 직접 단위 테스트 추가) | 13~14주차 인지 | Must 완료 후 테스트 안정성 보강 차원에서 정리. |
| **Could** | **설문 진행 중 실시간 예상 정확도(%) 표시 UI** | 14주차 시연 중 아이디어 언급 | 12/03 시연 중 향후 UX 개선안으로 언급했으나 Must 범위 밖이며 정확도 산식 검증 비용이 커 **16주차 향후 로드맵으로 명시 분리**. |
| **Could** | **리포트 PDF/CSV 내보내기 및 대표 결재 문서 자동 생성** | 아이디어 | 화면 렌더링만으로 데모 가치 충족. 문서 레이아웃 검증 비용이 커 16주차 향후 로드맵으로 이관. |
| **Could** | **로그인·다중 사용자·월별 구독 추이 DB 영구 저장 / 극초기 툴 발굴·비SaaS B2B 확장** | 아이디어 | 인증·DB 도입은 15주차 신규 기술 리스크가 크고 1회성 진단 시연 동선에 불필요. 향후 과제로 이관. |
| **Could** | **드래그 앤 드롭 인터랙티브 조직도 UI 및 부서별 담당자 미니 설문 링크 배포·취합** | 14주차 아이디어 | 경영지원 1인이 전 부서 취향·숙련도를 대신 답하기 어려운 한계를 해결할 확장안이나, 구현 복잡도가 높아 16주차 향후 로드맵으로 제시. |
| **Won't** | **법인카드사·ERP·개별 SaaS 실시간 API / 크롤링 연동** | 초기 구상 제거 | 인증·보안·법적 리스크가 크며 15주차 첫 시도 불가. CSV 업로드 방식으로 영구 고정. |
| **Won't** | **실시간 환율 API 호출** | 제거 | 외부 네트워크 실패 지점 증가 대비 데모 가치가 낮아 카탈로그 고정 원화 단가로 대체. |
| **Won't** | **LLM의 직접 비용·적합도 수치 계산 및 구독 자동 해지 실행** | 설계 원칙상 금지 | 수치 환각 방지 및 최소 권한 원칙 준수를 위해 금액 계산은 Python 전담, 실행은 결재 근거 제시로 제한. |

---

### 1-4. 토큰 절감 아키텍처 전략 (14주차 구현 완료 · 15주차 유지)

13주차 실제 API 통합 테스트 결과(호출당 평균 입력 약 5,050토큰, 누적 약 39회 호출)를 분석하여, 14주차에 다음 4가지 토큰 통제 전략을 구현·검증 완료했다.

1. **호출 횟수 압축 (Multi-turn → 0토큰 1라운드 + 배치 설문 구조)**
   - 1라운드(업무 프로세스 P1~P5 선택)는 LLM을 호출하지 않는 **0토큰 고정 객관식 팝업**으로 처리하고, 후속 질문은 페이지당 최대 5문항 배치(`MAX_QUESTIONS_PER_PAGE = 5`)로 묶어 호출 횟수를 압축했다.
2. **Prompt Caching (`ephemeral`) 적용**
   - `data/slot_schema.json`(494행)을 `system` 첫 블록으로 배치하고 `cache_control: {"type": "ephemeral"}`을 적용해, 5분 내 연속 호출 시 2회차 이후 매 호출마다 **약 6,790~6,803토큰의 캐시 적중(`cache_read_input_tokens`)**을 실측 확인했다.
3. **초압축 요약 데이터(`billing_summary`) 전송**
   - 원시 CSV 행과 PII를 제외한 `총 월 비용`, `부서별 총액`, `부서별 사용 서비스 목록`만 `_build_billing_summary()`로 압축 전송해 토큰 급증 없이 예산 맥락 정확도를 높였다.
4. **모델 이원화 (`LLM_MODEL` 환경변수 전환)**
   - 개발·반복 테스트는 경량 모델(`claude-haiku-5-5`)을 유지하고, 최종 품질 확인 및 16주차 라이브 시연 시 환경변수(`LLM_MODEL`) 전환만으로 상위 모델(`claude-sonnet-4-6`)을 사용한다.

---

## 2장. 모듈 분해도

### 2-1. 계층 구조

BIRDS는 **화면(`app.py`) → 연결 창구(`backend.py`) → 코어(`core/`)** 3계층으로 나뉜다. 화면은 계산과 LLM 호출을 하지 않고, 수치 계산은 Python 코어가 전담하며, LLM은 질문 생성과 리포트 서술만 맡는다. 실행 코드는 Streamlit Community Cloud 배포 및 `pytest` 경로 유지를 위해 저장소 루트에 배치하고, 주차별 제출 산출물은 루트 직하 `week13/`, `week14/`, `week15/` 폴더로 정리한다.

```text
app.py (Streamlit 화면)
  │  업로드·탭·팝업 객관식 설문(@st.dialog)·리포트 화면, 실패 시 안내·재시도 버튼
  ▼
backend.py (화면 ↔ 코어 연결 창구)
  │  CSV 로드·감사 실행·billing_summary 생성·설문 페이지 상태·리포트·재시도·PII 제거
  ▼
core/
  ├─ data_processing.py   CSV·카탈로그·slot_schema 로드, PII 마스킹, 정제
  ├─ quant_analysis.py    유휴 좌석 누수, 기능 중복 탐지 (15주차: 가격·절감액 시뮬레이션)
  ├─ template.py          목적별 LLM 지시문 (question · context · report)
  ├─ llm_utils.py         프롬프트 조립, Claude API 호출(Prompt Caching), JSON 검증, 토큰 기록
  ├─ schema.py            LLM 입출력 형식 (QuestionBatch, FinalReport 등)
  └─ pipeline.py          코어 전체를 한 번에 실행 (테스트·배치용)
data/
  ├─ payment_history_raw_100_sample.csv   테스트용 결제 내역 100행
  ├─ saas_catalog_30_sample.json          SaaS 카탈로그 30종 (기능 태그·별칭)
  ├─ slot_schema.json                     설문 슬롯 정의 (C-01~, P1~P5), Prompt Caching 대상
  └─ test_data/                           예외 검증용 CSV (CP949·빈 행·열 누락)
demo_birds_45.csv                         최종 시연용 결제 내역
tests/                                    pytest 9개 파일 (5-4 매핑표)
docs/                                     설계 문서 원본(FINAL_DESIGN.md, flowchart_final.png 등)
ai_log/                                   팀원별 AI 사용·수정·검증 과정 기록
week13/ · week14/ · week15/               주차별 과제 제출 산출물 정리 폴더 (루트 직하)
```

> `core/template.py`는 지시문 문구만 담고, `llm_utils.build_prompt_template()`이 이를 불러와 데이터와 `<<<USER_DATA>>>` 구분자로 조립한다. 문구 수정이 호출 코드에 영향을 주지 않도록 분리했다.

---

### 2-2. 모듈별 책임

| 모듈 | 책임 | 입력 → 출력 | 하지 않는 일 | 현재 상태 |
| :--- | :--- | :--- | :--- | :---: |
| **`app.py`** | 업로드·탭·팝업 객관식 설문·리포트 화면, 예외별 안내·`다시 시도` 버튼 | 사용자 조작 → 화면 | 계산, LLM 직접 호출 | **14주차 완료** (팝업 객관식 설문, 이전 답변 되돌리기, 전체 스킵) |
| **`backend.py`** | 화면이 부르는 함수 모음, 설문 페이지 상태 관리, 재시도·파싱 재요청, PII 제거 | DataFrame·설문 상태 → 화면용 dict | 화면 그리기 | **14주차 완료** (설문 페이지 함수 3종, `billing_summary`) |
| **`data_processing.py`** | 인코딩 복구 후 정제, 표기 보정, PII 마스킹, 정적 JSON 로드 | 원본 DataFrame·카탈로그 → 정제 DataFrame·경고 목록 | 분석, LLM | **14주차 완료** (`load_static_json`) |
| **`quant_analysis.py`** | 유휴 좌석·기능 중복 계산 (수치는 전부 Python) | 정제 DataFrame → `seat_leakage`, `duplicate_tags` | LLM | 13주차 완료<br>→ **15주차** Must 3 `simulate_cost_optimization` 추가 |
| **`template.py`** | 목적별 LLM 지시문 문구 보관 | — → 지시문 문자열 | 데이터 조립, API 호출 | **14주차 완료** (객관식 `options` 지시, 내부 코드 노출 금지)<br>→ **15주차** `summary` 개조식 지시 |
| **`llm_utils.py`** | 프롬프트 조립, API 호출, 응답 검증, 토큰 기록 | 상태·요약 데이터 → 검증된 dict | 수치 계산 | **14주차 완료** (Prompt Caching, `billing_summary` 전송) |
| **`schema.py`** | LLM 응답 형식 정의 | — | — | **14주차 완료** (`QuestionItem.options`, `can_finish_now` 생략 허용) |
| **`pipeline.py`** | 코어 단계를 순서대로 실행 | CSV·카탈로그 → 전체 결과 dict | 화면 | 13주차 완료 |

#### 모듈별 아는 것 / 모르는 것 (정보 은닉)

각 모듈이 다루는 정보(아는 것)와, 설계상 일부러 접근하지 않는 정보(모르는 것)를 1줄로 정리한다. 한 모듈을 고쳐도 다른 모듈이 깨지지 않고, 원본 데이터·PII가 LLM까지 흘러가지 않음을 모듈 단위로 보장한다.

| 모듈 | 아는 것 | 모르는 것 |
| :--- | :--- | :--- |
| **`app.py`** | 화면 상태(`st.session_state`)와 사용자 조작 | 계산식, 프롬프트 문구, API 키 |
| **`backend.py`** | 어떤 코어 함수를 어떤 순서로 부를지, 설문 페이지 상태 | 화면 배치, 프롬프트 문구 |
| **`data_processing.py`** | 결제 CSV 열 규칙, 표기 보정·마스킹 규칙 | 분석 결과, LLM 존재 |
| **`quant_analysis.py`** | 좌석·비용·기능 태그 계산 규칙 | LLM 존재, 화면 |
| **`template.py`** | 목적별 지시문 문구 | 실제 데이터 값, API 호출 방법 |
| **`llm_utils.py`** | 프롬프트 조립·API 호출·응답 검증 방법 | 원본 결제 행, `card_holder_pii` (압축 요약만 받음) |
| **`schema.py`** | LLM 입출력 키·타입 계약 | 계약을 채우는 방법 |
| **`pipeline.py`** | 코어 단계 실행 순서 | 화면, 세션 상태 |

---

### 2-3. 데이터 흐름 (6단계)

| 단계 | 처리 | 담당 함수 | LLM 호출 | 현재 상태 |
| :---: | :--- | :--- | :---: | :---: |
| **1** | CSV 업로드·인코딩 복구 (UTF-8 → CP949), 빈 파일·10만 행 초과 차단 | `backend.load_csv_with_encoding`, `app.py` | — | 13주차 완료 |
| **2** | PII 마스킹·정제 (부서명·서비스명·금액·주기 보정) | `dp.mask_pii_data`, `dp.clean_billing_csv` | — | 13주차 완료 |
| **3** | 유휴 좌석·기능 중복 분석, 부서별 비용 압축 요약 | `qa.calculate_seat_leakage`, `qa.detect_duplicate_tags`, `backend._build_billing_summary` (`run_audit_from_df`가 실행) | — | 13주차 완료<br>**14주차 완료** (`billing_summary`) |
| **4** | 주 업무 선택(P1~P5 고정 객관식) 후 맞춤 객관식 질문 1페이지 생성 | `backend.initialize_chat`, `generate_chat_question_page` | 1회* | **14주차 완료** (업무 선택 0토큰 + 팝업 객관식 설문) |
| **5** | 페이지별 답변·스킵 제출, 이전 페이지 되돌리기, 전체 스킵 | `backend.submit_chat_page`, `rewind_chat_to_page`, `skip_whole_chat` | 페이지당 1회* | **14주차 완료** |
| **6** | 최종 리포트 (요약 + 추천 조합) | `backend.generate_final_report` | 1회 | 13주차 완료 (수치는 "정보 없음")<br>→ **15주차** Must 3 가격·절감액 연결, `summary` 개조식 |

\* 4단계의 업무 선택 팝업은 LLM을 부르지 않는다(0토큰). 남은 슬롯이 없으면 질문 생성을 건너뛰고(0회), 되돌리기는 이미 받은 질문을 재사용하며, 전체 스킵은 호출 없이 종료한다. `run_audit_from_df`는 LLM을 호출하지 않는다.

> LLM에는 3단계 압축 요약(`seat_leakage`, `duplicate_tags`, `billing_summary`)만 보내고, `card_holder_pii`는 `_strip_pii`로 한 번 더 제거한다. `slot_schema.json`은 `system` 블록 맨 앞에 두어 Prompt Caching으로 재사용한다. 화면의 "LLM 전송 데이터" 미리보기와 실제 전송 내용은 같은 함수(`get_llm_summary_preview`)로 만든다.

---

## 3장. 함수 명세

핵심 함수의 책임·입출력·예외 처리를 정리한다. 형식은 팀 노션 "함수 명세서 & 테스트 케이스 표"의 입출력 명세 열(함수명·책임·입력·출력·LLM 목)을 따르고, 예외·경계 열을 더했다.

> **이번 명세에서 제외한 함수**: 화면 표시만 돕는 보조 함수 `get_filter_options`, `get_chart_data`, `get_duplicate_table`, `rename_columns_for_display`, `get_required_columns_guide`, `get_template_csv_bytes`, 내부 변환·검증 함수(`_to_json_safe`, `_strip_pii`, `_record_chat_page_answers`, `_validate_typed_dict_keys`, `parse_date`, `normalize_cycle`, `normalize_department`, `build_alias_map`, `to_monthly`, `adapt_duplicate_pairs_for_json`, `summarize_analysis_for_llm` 등), 이전 버전 호환 래퍼(`load_csv_with_fallback`)와 테스트용 Mock·fixture(`_call_llm_request_mock`, `make_fixture`)는 상위 함수 명세에 포함되거나 데이터 흐름을 바꾸지 않아 제외했다.

### 3-1. `backend.py` (화면이 호출하는 함수)

| 함수명 | 책임 (한 문장) | 입력 | 출력 | LLM 목 | 예외·경계 처리 |
| :--- | :--- | :--- | :--- | :---: | :--- |
| **`load_csv_with_encoding(uploaded_file: IO[bytes]) -> tuple[pd.DataFrame, str]`** | 업로드 파일을 인코딩을 판별해 읽는다. | 업로드 파일 객체 | `(원본 DataFrame, "utf-8" 또는 "cp949")` | 아니오 | UTF-8 실패 시 `seek(0)` 후 CP949 재시도, 빈 파일·파싱 실패·두 인코딩 모두 실패 → `ValueError` |
| **`run_audit_from_df(raw_df: pd.DataFrame, catalog_path: str = DEFAULT_CATALOG_PATH) -> dict[str, Any]`** | PII 마스킹·정제·정량 분석을 실행한다. **LLM은 호출하지 않으며, 역질문 생성은 진단 시작 후로 지연한다.** | 원본 DataFrame, 카탈로그 경로 | `clean_df`, `clean_warnings`, `row_count`, `warning_count`, `seat_leakage`, `duplicate_tags`, `billing_summary`, `llm_questions`(빈 `questions`) | 아니오 | `None`·0행 → `ValueError`, 정제 후 0행 → `ValueError`, 카탈로그 부재 → `FileNotFoundError` |
| **`_build_billing_summary(clean_df: pd.DataFrame) -> dict[str, Any]`** *(14주차 신규)* | LLM 전송용 초압축 비용 요약을 만든다. | 정제·마스킹된 DataFrame | `{"total_monthly_krw": int, "by_department": {부서: {"total_krw": int, "services": [...]}}}` | 아니오 | `None`·빈 DataFrame·필수 열(`department`, `service_name`, `monthly_cost_krw`) 누락 → `{}`, 비용 숫자 변환 실패 → 0, 부서·서비스 열만 집계해 PII 미포함 |
| **`filter_and_summarize(clean_df: pd.DataFrame, department: str = "전체", billing_cycle: str = "전체") -> dict[str, Any]`** | 부서·결제 주기 필터를 적용하고 KPI 수치를 낸다. | 정제 DataFrame, 부서, 결제 주기 | `filtered_df`, `total_cost`, `wasted_seats`, `wasted_cost`, `row_count` | 아니오 | `"전체"`면 필터 미적용, 결과 0건 → 수치 0, 좌석 0 → 단가 0으로 처리 |
| **`initialize_chat(audit_result: dict[str, Any], session_id: str, work_types: list[str]) -> dict[str, Any]`** | 선택한 주 업무(P1~P5)에 맞는 대화 상태를 만들고 질문 생성은 지연한다. | 감사 결과, 세션 ID, 주 업무 목록 | `state`(`missing_slots` = 공통 + 선택 프로세스 슬롯), `questions=[]`, `chat_history=[]`, `audit_context` | 아니오 | `work_types` 빈 목록·미지원 값 → `ValueError`, 중복 선택은 1회로 정리 |
| **`get_ai_reply(messages: dict[str, Any], audit_context: dict[str, Any] \| None = None) -> list[dict[str, Any]]`** | 현재 상태의 미응답 슬롯으로 질문 생성 프롬프트를 만들어 LLM을 호출하고 질문 목록을 정리한다. | `{"messages", "state"}`, 분석 요약 | `[{question, slot_id, category, priority, options?}, ...]` | 예 | `messages`·`state`가 dict가 아님 → `TypeError`, 미응답 슬롯 없음 → LLM 미호출·`[]`, 응답 중 미응답 슬롯이 아니거나 중복된 `slot_id`는 버림, `options`가 리스트일 때만 포함 |
| **`generate_chat_question_page(state: dict[str, Any], audit_context: dict[str, Any] \| None = None) -> dict[str, Any]`** *(14주차 신규)* | 미응답 슬롯에 대한 객관식 질문 묶음(1페이지)을 생성한다. | 상태, 분석 요약 | `state`, `state_before`(되돌리기용 사본), `questions`, `finished` | 예 | 남은 슬롯 없음 → LLM 미호출·`end_reason="completed"`, 생성 질문 0개 → `end_reason="no_questions"`, 페이지당 최대 5문항, API·파싱 예외는 UI로 전달 |
| **`submit_chat_page(state: dict[str, Any], answers: dict[str, str], skipped_slots: list[str], audit_context: dict[str, Any] \| None = None) -> dict[str, Any]`** *(14주차 신규)* | 현재 페이지의 답변·스킵을 검증·반영하고 다음 페이지를 생성한다. | 상태, 슬롯별 답변, 스킵 슬롯, 분석 요약 | `state`, `questions`, `finished` (다음 페이지 생성 시 `state_before` 포함) | 예 | 미응답 문항·현재 질문에 없는 문항·답변/스킵 동시 제출·빈 답변 → `ValueError`, 남은 슬롯 없음 → LLM 미호출·`end_reason="completed"`, 그 외 `round_number + 1` 후 다음 페이지 생성 |
| **`rewind_chat_to_page(state_before: dict[str, Any], questions: list[dict[str, Any]]) -> dict[str, Any]`** *(14주차 신규)* | 이전 페이지 시작 시점의 상태로 되돌려 해당 질문 묶음부터 다시 답하게 한다. | 페이지 시작 시점 상태, 그 페이지 질문 | 복원된 `state` | 아니오 | 입력을 깊은 복사해 원본 불변, 기존 질문 재사용으로 LLM 재호출 없음(0토큰), `end_reason=None`·`user_requested_finish=False`로 초기화 |
| **`submit_chat_answer(state: dict[str, Any], answer: str, question: dict[str, Any], audit_context: dict[str, Any] \| None = None) -> dict[str, Any]`** | 한 질문의 답변을 슬롯에 채우고 다음 질문을 정한다. | 상태, 답변, 질문, 분석 요약 | `state`, `finished`, `next_question` | 예 | 현재 질문 묶음을 모두 처리하면 LLM으로 다음 묶음 생성, 생성된 질문이 없으면 `end_reason="completed"` |
| **`skip_chat_question(state: dict[str, Any], question: dict[str, Any], audit_context: dict[str, Any] \| None = None) -> dict[str, Any]`** | 질문 하나를 건너뛰고 상태를 갱신한다. | 상태, 질문, 분석 요약 | `state`, `finished`, `next_question` | 예 | 해당 슬롯을 `skipped_slots`로 이동, 묶음 소진 시 LLM으로 다음 묶음 생성, 없으면 `end_reason="completed"` |
| **`skip_whole_chat(state: dict[str, Any], answers: dict[str, str] \| None = None, skipped_slots: list[str] \| None = None) -> dict[str, Any]`** | 현재 페이지의 입력을 반영한 뒤 대화 전체를 종료한다. | 상태, 현재 페이지 답변·스킵 | `state`, `finished=True` | 아니오 | `can_finish_now=True`, `user_requested_finish=True`, `end_reason="skipped"`, 현재 질문에 없는 문항·답변/스킵 동시 제출 → `ValueError` |
| **`get_llm_summary_preview(audit_context: dict[str, Any] \| None) -> dict[str, Any]`** | LLM에 실제로 보낼 요약을 PII 없이 만든다. | 분석 결과 | `seat_leakage`, `duplicate_tags`, `billing_summary` | 아니오 | `None` → 빈 목록·빈 dict, `card_holder_pii` 키 재귀 제거, 화면 미리보기와 실제 전송 내용 동일 |
| **`generate_final_report(state: dict[str, Any] \| None, audit_context: dict[str, Any] \| None) -> dict[str, Any]`** | 상태와 요약으로 최종 리포트를 생성한다. | 상태(없어도 됨), 분석 결과 | `FinalReport` (`summary`, `candidate_sets`) | 예 | 상태가 비면 기본 상태(C-01~C-04 미입력)로 잠정 추천, API·파싱 예외는 UI로 전달 |
| **`get_token_usage() -> dict[str, Any]`** | 누적 토큰 사용량을 조회한다. | — | `calls`, `input_tokens`, `output_tokens`, `total_tokens`, `last` | 아니오 | 기록 없으면 0, `last=None` |
| **`_call_with_retry(prompt: str, max_retries: int = 2) -> str`** | 일시 오류에 재시도하며 API를 호출한다. | 프롬프트 | 응답 원문 | 예 | `RateLimitError`·`APITimeoutError` → **최초 1회 + 1초 대기 후 1회 재시도**, 재실패 시 예외 전달 (SDK 자동 재시도는 `max_retries=0`) |
| **`_call_and_parse_llm_response(prompt: str, schema: type) -> Any`** | 응답을 검증하고 실패 시 다시 요청한다. | 프롬프트, 형식 | 검증된 dict | 예 | 파싱 실패 → 1회 재요청, 또 실패 → `LLMResponseError(raw_response)` |

---

### 3-2. `core` (계산·LLM)

| 함수명 | 책임 (한 문장) | 입력 | 출력 | LLM 목 | 예외·경계 처리 |
| :--- | :--- | :--- | :--- | :---: | :--- |
| **`load_billing_csv(file_path: str) -> pd.DataFrame`** | 결제 내역 CSV를 원본 문자열 DataFrame으로 읽는다. | 파일 경로 | 모든 값이 문자열인 DataFrame | 아니오 | 헤더만 있으면 빈 DataFrame, 파일 부재 → `FileNotFoundError`, 0바이트·인코딩·형식 오류 → `ValueError` |
| **`load_saas_catalog(catalog_path: str) -> dict[str, Any]`** | 카탈로그 JSON을 읽고 필수 키를 검증한다. | 파일 경로 | `meta`·`tools`를 포함한 catalog dict | 아니오 | 파일 부재 → `FileNotFoundError`, 깨진 JSON·최상위/`meta`/`tools` 타입 오류·도구 필수 키 누락 → `ValueError`, `tools` 빈 목록 허용 |
| **`load_static_json(file_path: str) -> str`** *(14주차 신규)* | 정적 JSON 파일(`slot_schema.json`)을 읽어 Prompt Caching용 문자열로 반환한다. | 파일 경로 | JSON 문자열 (`ensure_ascii=False`) | 아니오 | 경로가 `str`이 아님 → `TypeError`, 파일 부재 → `FileNotFoundError`, 깨진 JSON → `ValueError` |
| **`mask_pii_data(df: pd.DataFrame) -> pd.DataFrame`** | 카드 소유자 정보를 `[REDACTED]`로 마스킹한다. | DataFrame | 마스킹된 사본 DataFrame | 아니오 | DataFrame이 아님 → `TypeError`, 빈 DataFrame → 사본 반환, PII 열이 없으면 그대로 |
| **`clean_billing_csv(df: pd.DataFrame, catalog: dict[str, Any]) -> tuple[pd.DataFrame, list[dict]]`** | 표기를 보정하고 잘못된 행을 제외한다. | DataFrame, 카탈로그 | `(정제 DataFrame, 경고 목록)` | 아니오 | 서비스명 별칭·부서명 표준화, 금액 기호 제거, 날짜·주기·음수 금액·중복 거래 제외, 필수 열 누락 → `ValueError` |
| **`calculate_seat_leakage(clean_df: pd.DataFrame) -> list[SeatLeakage]`** | 서비스별 유휴 좌석과 낭비 금액을 계산한다. | 정제 DataFrame | `[{service_name, inactive_seats, wasted_spend}, ...]` | 아니오 | 빈 DataFrame → `[]`, DataFrame이 아님 → `TypeError`, 필수 열 누락 → `KeyError`, 결측·음수·좌석 0·`active_users > seat_count` → `ValueError` |
| **`detect_duplicate_tags(clean_df: pd.DataFrame, catalog: dict) -> list[DuplicatePair]`** | 기능 태그를 공유하는 서비스 쌍을 찾는다. | 정제 DataFrame, 카탈로그 | `[{tools, common_tags}, ...]` (`set` → 전송 전 `_to_json_safe`로 변환) | 아니오 | 빈 DataFrame·빈 카탈로그 → `[]`, 카탈로그에 없는 서비스는 제외, DataFrame이 아님 → `TypeError` |
| **`build_prompt_template(purpose: PromptPurpose, state: ConversationState, extra_data: dict \| None = None) -> str`** | 목적별 지시문과 데이터를 조립한다. | `"question"`/`"context"`/`"report"`, 상태, 요약 | 프롬프트 문자열 (지시문 `<<<USER_DATA>>>` 데이터) | 아니오 | 허용 외 purpose → `ValueError`, 타입 오류·직렬화 불가 → `TypeError`, `context`/`report`에서 상태·요약 모두 비면 `ValueError`, `question_history`·`answer_history` 제외, 데이터는 `<데이터>` 구분자로 감싸 인젝션 방어 |
| **`_split_system_and_user(prompt: str, slot_schema: str \| None) -> tuple[list[dict[str, Any]], str]`** *(14주차 신규)* | 프롬프트를 `system` 블록과 `user` 텍스트로 나눈다. | 프롬프트, 슬롯 스키마 문자열 | `(system 블록 목록, user 텍스트)` | 아니오 | `slot_schema`를 `system` 맨 앞에 두고 `cache_control: ephemeral` 적용, `slot_schema` 없으면 캐시 블록 생략, 구분자 없으면 전체를 `user`로 전송 |
| **`call_llm_request(prompt: str, slot_schema: str) -> str`** | Claude API를 호출하고 텍스트를 반환한다. | 프롬프트, 슬롯 스키마 문자열 | 응답 원문 | 예 | `USE_MOCK=true` → Mock 응답, 연결 5초·응답 60초 타임아웃, SDK `max_retries=0`, 프롬프트가 `str`이 아니거나 `"출력 형식:"` 미포함 → `AssertionError` |
| **`parse_and_validate_json(raw_response: str, schema: type[DTO]) -> DTO`** | 응답 JSON이 형식에 맞는지 검증한다. | 원문, DTO 형식 | 검증된 dict | 아니오 | 코드펜스 제거 후 파싱, 깨진 JSON·필수 키 누락·허용 외 키/값 → `ValueError`, 값 타입 오류·허용 외 DTO·JSON이 객체가 아님 → `TypeError` |
| **`run_pipeline_from_data(raw_df: pd.DataFrame, catalog: dict[str, Any], schema: str, initial_state: ConversationState \| None = None) -> dict[str, Any]`** | 마스킹→정제→분석→요약→역질문·리포트 생성을 한 번에 실행한다 (테스트·배치용, 화면은 미사용). | 원본 DataFrame, 카탈로그, 슬롯 스키마, 초기 상태 | `meta`, `clean_data`, `warnings`, `summary`, `llm_questions`, `llm_report`, `schema` | 예 | `initial_state=None` → 기본 상태 사용, 입력 타입 불일치 → `TypeError`, 필수 열 누락·스키마 검증 실패 → `ValueError` |
| **`log_usage(response) -> None`** | 호출별 토큰 사용량을 기록한다. | API 응답 | — | 아니오 | `USAGE_LOG`에 누적 (앱 재시작 시 초기화), 캐시 쓰기·읽기 토큰 로그 출력 |

#### Must 3 선설계: `core/quant_analysis.py` 카탈로그 가격·절감액 시뮬레이션 *(15주차 구현 예정, 12/05 팀 합의 A0 확정)*

| 함수명 | 책임 (한 문장) | 입력 | 출력 | LLM 목 | 예외·경계 처리 |
| :--- | :--- | :--- | :--- | :---: | :--- |
| **`simulate_cost_optimization(clean_df: pd.DataFrame, catalog: dict[str, Any], must_keep: list[str] \| None = None) -> dict[str, Any]`** | 좌석 정리·최저 비용·통합 최적화 세 전략의 월 비용·절감액·목표 적합도를 Python으로 계산한다. | `service_name`, `seat_count`, `active_users`, `monthly_cost_krw`가 있는 정제 DataFrame, SaaS 카탈로그, 유지 필수 도구 목록 | `current_monthly_cost_krw`, `candidate_tools`, `pricing_simulation` | 아니오 | 빈 DataFrame → `0`·빈 리스트, `must_keep` 도구 및 미등록 도구 유지, 비어 있지 않은 입력에 필수 열 누락 → `KeyError` |

**반환 구조** (키 이름은 `core/template.py` report 지시문의 `candidate_tools`·`pricing_simulation`과 동일)

| 키 | 타입 | 내부 키 | 설명 |
| :--- | :--- | :--- | :--- |
| `current_monthly_cost_krw` | `int` | — | 현재 구독 중인 전체 도구의 월 비용 합계 |
| `candidate_tools` | `list[dict]` | `set_id: int`, `strategy_key: str`, `title: str`, `tools: list[str]`, `removed: list[str]`, `seat_trims: list[dict]`, `fit_percent: int` | `"seat_cleanup"`은 중복 태그와 무관하게 모든 도구를 유지하고 활성 사용자 수까지 좌석을 줄인다. `"min_cost"`는 월 비용이 최소가 되도록 기능 태그를 보존하며, 중복 연결 그룹의 활성 사용자 비율이 60% 이상인 도구와 `must_keep` 도구를 반드시 유지한다. `"중복 통합형"`(`dedup_consolidation`)은 기존 안정형 기준(활성 사용자가 적은 도구부터 제거)을 사용한다. |
| `pricing_simulation` | `list[dict]` | `set_id: int`, `monthly_cost_krw: int`, `monthly_saving_krw: int` | `set_id`로 `candidate_tools`와 1:1 연결, `monthly_saving_krw = current_monthly_cost_krw - monthly_cost_krw` |

**설계 원칙**
- `seat_cleanup`은 `monthly_cost_krw / seat_count`를 좌석당 월 비용으로 보고 정리 좌석 수만큼 차감한다. `seat_trims`는 `service`, `from_seats`, `to_seats`, `monthly_saving_krw`를 기록한다.
- `min_cost`와 `dedup_consolidation`은 조합 후에도 기존 도구들의 **기능 태그(`category_tags`)가 하나도 사라지지 않아야** 후보로 인정한다.
- `fit_percent`는 `seat_cleanup`의 좌석 감축률, `min_cost`의 월 비용 절감률, `dedup_consolidation`의 활성 사용자 유지율과 월 비용 절감률 평균으로 계산한다.
- `tools`·`removed`는 JSON 직렬화를 위해 `set`이 아닌 `list[str]`로 반환한다.
- 수치는 Python이 전부 계산하고, LLM은 이 결과를 받아 근거·장단점 서술만 담당한다 (LLM의 수치 재계산 금지).
- 단위 테스트 명세(정상 2·경계 1·예외 1)는 5-4 매핑표에 연결한다.

---

### 3-3. LLM 입출력 JSON 스키마 계약 및 방어 동작

LLM 출력은 확률적 결과이므로 `core/schema.py`의 `TypedDict` 계약을 기준으로 `parse_and_validate_json()`이 키·타입·허용값을 강제 검증한다.

| 출력 DTO | 필수 키 및 타입 계약 | 선택/확장 키 및 허용값 | 위반 시 방어 동작 |
| :--- | :--- | :--- | :--- |
| **`QuestionBatch`** | `round_number: int`<br>`questions: list[QuestionItem]` | `can_finish_now: NotRequired[bool]` *(생략 가능)*<br>각 `QuestionItem`:<br>- `question: str`, `slot_id: str`, `category: str`<br>- `priority: Literal["required", "conditional", "optional"]`<br>- `options: NotRequired[list[str]]` *(14주차 객관식 확장; 비어 있으면 UI가 주관식 폴백)* | 마크다운 코드펜스 제거 후 `json.loads()` → 키/타입 불일치 시 `ValueError`/`TypeError` → `_call_and_parse_llm_response()`가 **1회 자동 재요청** → 재실패 시 `LLMResponseError(raw_response)` 전달 및 UI `다시 시도` 버튼 노출 |
| **`FinalReport`** | `summary: str`<br>`candidate_sets: list[dict]` | `candidate_sets[]` 항목:<br>- `set_id`, `title`, `fit_percent`, `monthly_cost_krw`, `monthly_saving_krw`, `matching_reasons`, `tradeoffs`, `recommendations`, `approval_summary`<br>- 미산출 수치(`null`) 허용 → UI에서 `"정보 없음"` 안전 표시 | 동일(코드펜스 방어 + 1회 자동 재요청 + 재실패 시 원문 보존 및 `다시 시도` 버튼). 외부 테스트는 실제 API 대신 Mock 응답(정상·깨진 JSON·스키마 위반)으로 비용 없이 검증 |

---

## 4장. 종합 시퀀스 플로우차트

### 4-1. 3계층(UI · 백엔드 · LLM) 정상 및 예외 분기 흐름

![종합 시퀀스 플로우차트](./flowchart_final.png)

- **주요 예외·방어 분기 5종 요약**
  1. **행 수 상한 차단 (`app.py`)**: 10만 행 초과 CSV 업로드 시 상태 초기화 후 기간 분할 업로드 안내(`st.error` + `st.stop`)
  2. **인코딩 복구 및 CSV 검증 (`backend.py` · `core/data_processing.py`)**: UTF-8 실패 시 `seek(0)` 후 CP949 자동 폴백(성공 시 `detected_encoding="cp949"` 유지), 빈 파일·파싱 실패·필수 열 누락·정제 후 0행·카탈로그 부재 시 상태 초기화 후 `st.error` + `st.stop`
  3. **API 일시 오류 재시도 (`backend._call_with_retry`)**: `RateLimitError`·`APITimeoutError` 발생 시 1초 대기 후 1회 자동 재시도(연결 5초·응답 60초, `slot_schema.json` Prompt Caching 적용), 재실패·기타 API 오류 시 Traceback 비노출 안내 및 `다시 시도` 버튼 제공
  4. **JSON 스키마 검증 및 자동 재요청 (`backend._call_and_parse_llm_response`)**: 첫 파싱 실패 시 동일 프롬프트 1회 자동 재요청, 재실패 시 `LLMResponseError`로 응답 원문(`llm_raw_response`) 보존 및 `다시 시도` 버튼 제공
  5. **Rerun 보호 (`st.session_state`)**: 동일 `uploaded_file_id`의 CSV 재분석 차단, 설문 상태(`chat_state`·`survey_pages`) 및 최종 리포트(`final_report`)를 세션에 저장해 일반 위젯 Rerun 시 LLM API 재호출 방지

---

### 4-2. `st.session_state` 상태 보존 항목 (상세: `docs/session_state_design.md`)

#### 1) `st.session_state` 전체 키

| 키 이름 | 자료형 / 기본값 | 초기화·수명 | 읽는 곳 / 역할 | 쓰는 곳 |
| :--- | :--- | :--- | :--- | :--- |
| `audit_result` | `dict` / `None` | 상단 가드 `None`; 파일 변경 시 리셋 | 결과 안내, 필터·차트·정제 표, 챗봇 컨텍스트 생성의 원천 | CSV 분석 성공 시 `backend.run_audit_from_df()` 결과 저장 |
| `uploaded_file_id` | `str` / `None` | 상단 가드 `None`; 파일 변경 시 리셋 | 현재 업로드가 새 파일인지 판단해 CSV 재처리를 막음 | CSV 분석 성공 시 현재 `uploaded.file_id` 저장 |
| `detected_encoding` | `str` / `None` (`"utf-8"` 또는 `"cp949"`) | 상단 가드 `None`; 파일 변경 시 리셋 | CP949 업로드 경고 표시; Rerun 후에도 유지 | CSV 로드 성공 시 실제 사용 인코딩 저장 |
| `dept_filter` | `str` / `"전체"` | `FILTER_DEFAULTS`; 파일 변경·제거 시 기본값 복원 | 부서 필터 및 `filter_and_summarize()` 입력 | `key="dept_filter"` 사이드바 selectbox |
| `cycle_filter` | `str` / `"전체"` | `FILTER_DEFAULTS`; 파일 변경·제거 시 기본값 복원 | 결제 주기 필터 및 `filter_and_summarize()` 입력 | `key="cycle_filter"` 사이드바 selectbox |
| `chat_state` | `dict` / `None` | 상단 가드 `None`; 파일 변경·진단 초기화 시 리셋 | 설문 진행·완료 판단, 현재 질문·슬롯 상태; 백엔드 답변/스킵/리포트 입력 | `initialize_chat`, 페이지 제출·되감기·스킵 결과 |
| `chat_history` | `list[dict]` / `[]` | 상단 가드 `[]`; 새 진단 또는 파일 변경 시 비움 | 현재 `app.py`에서 별도 렌더링하지 않는 대화 메시지 버퍼; 화면의 질문 이력은 `survey_pages`로 렌더링 | 사용자 답변, assistant 질문, 스킵 안내를 append |
| `chat_finished` | `bool` / `False` | 상단 가드 `False`; 새 진단/파일 변경 시 초기화 | 질문 입력 화면과 완료 화면 분기 | 페이지 생성·제출 결과, 전체 스킵에서 갱신 |
| `chat_audit_context` | `dict` / `None` | 상단 가드 `None`; 파일 변경·진단 초기화 시 리셋 | 후속 질문·최종 리포트 요청에 전달하는 집계 요약 | `initialize_chat()`에서 생성한 요약 컨텍스트 저장 |
| `final_report` | `dict` / `None` | 상단 가드 `None`; 새 진단·파일 변경 시 초기화 | 추천 후보 렌더링; `None`일 때만 최종 리포트 생성 버튼 표시 | `generate_final_report()` 정상 완료 결과 저장 |
| `pending_llm_operation` | `dict` / `None` | 상단 가드 `None`; 성공 시 제거, 파일 변경 시 리셋 | 실패한 CSV 분석/질문/리포트 작업을 식별하고 재시도 UI 표시 | LLM 작업 시작·실패 때 `{kind, ...}` 작업 저장 |
| `llm_error_message` | `str` / `None` | 상단 가드 `None`; 성공·파일 변경 시 제거 | 실패 시 오류 유형 안내 | `_execute_llm_operation()` 예외 처리 |
| `llm_raw_response` | `str` / `None` | 상단 가드 `None`; 파일 변경·재시도 시작 시 제거 | 파싱 재시도 후에도 실패한 응답 원문 표시 | `LLMResponseError.raw_response` 보존 |
| `survey_open` | `bool` / `False` | 설문 기본값 루프; 종료·파일 변경 시 닫음 | 상세 진단 팝업을 열지 판단 | 진단 시작, 설문 이어하기, 팝업 닫기·완료 동작 |
| `survey_work_type` | `list[str]` / `[]` | 설문 기본값 루프; 파일 변경·진단 초기화 시 비움 | 현재 설문 업무 유형 표시 | 진단 시작 성공 시 선택 유형 저장 |
| `survey_work_type_draft` | `list[str]` / `[]` | 설문 기본값 루프; 파일 변경·진단 초기화 시 비움 | 설문 팝업을 닫았다 다시 열 때 업무 유형 선택 복원 | 업무 유형 선택 변경·팝업 닫기 시 갱신 |
| `survey_work_type_selection` | `list[str]` / `[]` | 설문 기본값 루프; 파일 변경·진단 초기화 시 비움 | 업무 유형 선택 위젯 값 | `st.pills`의 `key`; 진단 시작 시 선택 유형 확정 |
| `survey_pages` | `list[dict]` / `[]` | 설문 기본값 루프; 파일 변경·진단 초기화 시 비움 | 질문 페이지, 이전 답변, 작성 중 초안 및 페이지 이력 표시 | 질문 생성·제출·스킵·페이지 되감기에서 갱신 |
| `survey_page_index` | `int` / `0` | 설문 기본값 루프; 새 진단·파일 변경 시 0 | 현재/이전 질문 페이지 선택 | 페이지 이동·새 질문 생성·이력 보기에서 갱신 |
| `survey_history_open` | `bool` / `False` | 설문 기본값 루프; 파일 변경·새 진단에서 닫음 | 설문 팝업이 과거 대화 열람 모드인지 판단 | 완료 후 이전 답변 보기 등에서 설정 |
| `confirm_whole_skip_return_to_survey` | `bool` / `False` | 설문 기본값 루프; 파일 변경·확인 취소/완료 시 초기화 | 전체 스킵 확인 팝업을 닫거나 취소했을 때 설문 복귀 여부 | 전체 스킵 확인 팝업 진입 시 설정 |
| `confirm_restart_return_to_survey` | `bool` / `False` | 설문 기본값 루프; 파일 변경·확인 취소/완료 시 초기화 | 진단 초기화 확인 후 설문 복귀 여부 | 설문 내부에서 처음부터 다시 시작 선택 시 설정 |
| `chat_restart_page_index` | `int` / `None` | 설문 기본값 루프; 파일 변경·초기화 시 `None` | 현재 코드에서 읽는 곳 없이 `None`으로 초기화·재설정되는 호환/잔여 키 | 초기화 진입·완료 때 `None` 대입 |
| `chat_restart_return_to_survey` | `bool` / `False` | 설문 기본값 루프; 파일 변경·초기화 시 `False` | 재시작 취소 핸들러에서 설문 복귀 여부 확인; 현재 코드상 `True` 대입 경로 없음 | 초기화 진입·완료 때 `False` 대입 |
| `confirm_chat_restart` | `bool` / 팝업 호출 직전만 생성 | 상단 기본값 없음; `st.session_state.pop()`으로 읽으며 삭제 | 진단 초기화 확인 팝업을 띄우는 일회성 신호 | 진단 기록 초기화 버튼에서 `True` 설정 |
| `confirm_whole_skip` | `bool` / 팝업 호출 직전만 생성 | 상단 기본값 없음; `st.session_state.pop()`으로 읽으며 삭제 | 전체 스킵 확인 팝업을 띄우는 일회성 신호 | 전체 스킵 버튼에서 `True` 설정 |

#### 2) LLM 역질문 팝업의 동적 키

| 키 패턴 | 자료형 / 용도 | 생성·갱신 |
| :--- | :--- | :--- |
| `survey_answer_{page_index}_{slot_id}` | `str`; 선택지가 없는 질문의 직접 입력 | `st.text_area`; 답변 제출/초안 저장 시 반영 |
| `survey_choice_{page_index}_{slot_id}` | `str`; 객관식 선택 | `st.radio`; 옵션에 `"기타"`를 UI에서 추가 |
| `survey_other_{page_index}_{slot_id}` | `str`; `"기타"` 선택 시 보충 입력 | `st.text_input` |
| `survey_skip_{page_index}_{slot_id}` | `bool`; 해당 질문 스킵 표시 | 질문별 스킵/취소 버튼 |
| `survey_skip_button_{page_index}_{slot_id}` | Streamlit 버튼 상태 | 질문별 스킵 버튼의 명시적 위젯 키 |
| `retry_audit_llm`, `retry_chat_llm` | Streamlit 버튼 상태 | 오류 유형/화면에 따라 다시 시도 버튼에 부여되는 키 |

---

## 5장. 통합 테스트 시나리오

정상 흐름 E2E 2건(샘플 100행 6단계, 최종 시연 데이터), 회귀 시나리오 5건(12주차 교차 테스트 피드백 4건 + 인코딩 1건), 실패 방어 8건을 정리한다. 수치는 모두 12/07 `main`(`27d4111`) 코드를 `USE_MOCK=true`로 실행해 확인한 값이다.

### 5-1. 정상 흐름 (E2E)

**E2E-1. 샘플 데이터 6단계** (`data/payment_history_raw_100_sample.csv`)

| # | 단계 | 입력·조작 | 기대 결과 | 확인 방법 |
| :---: | :--- | :--- | :--- | :--- |
| **1** | 업로드 | 샘플 CSV 100행 | 유효 80건, 경고 50건 (보정 30·제외 20) | 화면 요약 수치 |
| **2** | 정제·마스킹 | — | `card_holder_pii` 마스킹, 부서명 표준화 | 정제 데이터 탭 (한글 컬럼명) |
| **3** | 정량 분석 | — | 월 약 2,875만 원, 유휴 488석·약 1,242만 원, 중복 83쌍 | KPI·차트 탭 |
| **4** | 주 업무 선택 → 질문 생성 | `진단 시작하기` → 팝업에서 주 업무(예: 개발·문서/PM) 선택 → `다음 단계` | 업무 선택까지 LLM 호출 0회, 이후 객관식 질문 1페이지(최대 5문항, 선택지 + 기타 직접 입력) 표시 | 팝업 화면, 토큰 로그 1회 |
| **5** | 설문 답변·스킵 | 페이지마다 선택지 고르기 또는 문항 스킵 → 제출, `이전 답변 보러 가기`로 되돌리기 | 남은 슬롯이 있으면 다음 페이지 생성, 없으면 추가 호출 없이 완료 메시지, 되돌리기는 0토큰 | "모든 질문에 답변하거나 스킵했습니다" 메시지 |
| **6** | 리포트 | `분석 결과 보러가기` 클릭 | 요약 + 추천 조합 카드, 미산출 수치는 "정보 없음" | 리포트 화면, 토큰 로그 = 질문 페이지 수 + 1회 |

**E2E-2. 최종 시연 데이터** (`demo_birds_45.csv`, 12/22 발표 라이브 시연용)

| # | 단계 | 입력·조작 | 기대 결과 | 확인 방법 |
| :---: | :--- | :--- | :--- | :--- |
| **1** | 업로드·정제 | 시연 CSV 30행 (UTF-8) | 유효 **28건**, 경고 **6건** (보정 4·제외 2) | 화면 요약 수치 |
| **2** | KPI | 필터 `전체` | 월 총비용 **476만 7천 원**, 유휴 좌석 **67석**, 월 낭비 추정 **140만 2천 원** | KPI 카드 |
| **3** | 설문·리포트 | E2E-1의 4~6단계와 같은 조작 | 오류 없이 리포트 생성, LLM 전송 미리보기에 PII 없음 | 리포트 화면, 전송 데이터 미리보기 |

#### 5-1-1. 회귀 시나리오 (12주차 교차 테스트 피드백 + 인코딩)

R1~R4는 12주차 교차 테스트에서 받은 피드백 중 화면 흐름에 영향을 주는 항목이고, R5는 인코딩 자동 복구(5-2 F3)가 화면에서 유지되는지 보는 항목이다. 이미 고친 동작이 다시 깨지지 않는지 E2E로 확인한다.

| # | 피드백 (12주차 원본 번호) | 입력·조작 | 기대 결과 | 관련 테스트 / 확인 방법 |
| :---: | :--- | :--- | :--- | :--- |
| **R1** | 파일 교체 시 이전 결과 잔존 (#3) | 분석·설문 진행 중 다른 CSV로 교체 | `reset_upload_state()`로 이전 결과·부서/주기 필터·설문 상태 전부 초기화 후 새 파일 기준 표시 | 화면 확인 (`app.py` 전용 로직) |
| **R2** | 부서명 표기 불일치로 합산 누락 (#1, #2) | `HR`·`인사`·`인사팀`이 섞인 CSV | 하나의 부서로 표준화·합산, 사이드바 필터에 한 번만 표시 | `test_t08_department_variants_are_unified`, `test_t09_department_variants_are_summed_together` |
| **R3** | 업로드 전 필수 열 안내 부재 (#4) | 파일 없이 첫 화면 진입 | 필수 열 9종 안내 표 + 템플릿 CSV 다운로드 버튼 | `test_required_columns_guide_matches_validation_schema`, `test_template_csv_roundtrip_through_loader` |
| **R4** | 영어 컬럼명 노출 (#5) | 정제 데이터 탭 열기 | 표 컬럼명이 한글로 표시 | 화면 확인 (`rename_columns_for_display`) |
| **R5** | CP949 파일 경고 유지 (12주차 피드백 아님, 5-2 F3 연계) | CP949 CSV 업로드 후 필터 변경 | 자동 복구 후 정상 진행, 필터 Rerun 뒤에도 인코딩 경고 배너 유지 (`detected_encoding`) | `test_load_csv_with_encoding_cp949_fallback` + 화면 확인 |

> 용어·산출 기준 안내(#6·#7·#9 help 툴팁, #8 차트 기준 캡션)는 화면 문구 항목이라 E2E 대상에서 제외하고 배포 URL 화면으로 확인한다. #10(구독 유지/해지 추천)은 Must 3로 15주차에 구현한다.

---

### 5-2. 실패 방어

| # | 상황 | 입력 | 기대 결과 | 관련 테스트 |
| :---: | :--- | :--- | :--- | :--- |
| **F1** | 빈 파일 | 0바이트 파일, 헤더만 있는 CSV | 업로드 차단 + "결제 내역 행이 없습니다" | `test_load_csv_with_encoding_empty_file_raises`, `test_billing_header_only_returns_empty_frame` |
| **F2** | 10만 행 초과 | 100,001행 CSV | 업로드 차단 + "기간을 나눠 업로드" 안내 | 없음 (`app.py` 화면 코드에만 있음 → 배포 URL 캡처로 확인) |
| **F3** | 인코딩 깨짐 | CP949 CSV | 자동 복구 후 정상 진행 | `test_load_csv_with_encoding_cp949_fallback` |
| **F4** | 설문 전체 스킵 | 상태 없음 / 전체 프로세스 스킵 | 잠정 추천 생성 (오류 없음) | `test_generate_final_report_without_chat_state`, `test_skip_whole_chat_records_partial_answers_and_finishes` |
| **F5** | API 타임아웃·레이트리밋 | `RateLimitError`·`APITimeoutError` 발생 | 1초 대기 후 1회 재시도 → 실패 시 안내 + `다시 시도` 버튼 | `test_llm_request_retry_uses_exponential_backoff` (2건) |
| **F6** | JSON 파싱 실패 | 잘린 응답 | 1회 재요청 → 실패 시 원문 보존 후 안내 | `test_llm_response_is_requested_again_once_after_parse_error`, `test_llm_parse_error_preserves_final_raw_response` |
| **F7** | PII 유출 | PII 포함 분석 결과 | 전송 요약에 PII 없음 | `test_summary_preview_strips_pii_and_is_json_safe`, `test_billing_summary_excludes_pii` |
| **F8** | 설문 잘못된 제출 | 미응답 문항, 현재 페이지에 없는 문항, 답변·스킵 동시 제출 | `ValueError`로 차단, 상태 변경 없음 | `test_submit_chat_page_rejects_invalid_or_incomplete_responses`, `test_skip_whole_chat_rejects_slots_outside_current_page` |

---

### 5-3. 현재 결과 및 15주차 보완

| 구분 | 결과 |
| :--- | :--- |
| **`pytest` (Mock 모드)** | **101 passed, 1 skipped** (수집 102건), 실제 API 호출 0회 (12/07 `main` 기준). skip 1건은 `test_clean_billing_csv.py`의 샘플 파일 의존 테스트 |
| **실제 API** | 13주차 배포 URL에서 6단계 완주 확인 (`docs/WEEK13_PROCESS_REPORT.md`) |
| **15주차 보완** | Must 3 구현과 함께 5-4의 예정 테스트 4건 추가, 리포트 수치("정보 없음") → 가격·절감액 연결 후 E2E-1 6단계에 금액 검증 추가, F2 행 수 상한을 `backend` 함수로 옮겨 단위 테스트 추가 검토, `load_static_json` 직접 단위 테스트 추가 |

---

### 5-4. 함수 명세 ↔ 자동 테스트(`pytest`) 매핑표

건수는 `pytest` 수집 기준(파라미터 케이스 포함)이다. ★는 14주차 신규 핵심 함수 6종이다.

| 모듈 / 핵심 함수 | 매핑 테스트 파일 (건수) | 검증 범위 (정상 · 경계 · 예외) |
| :--- | :--- | :--- |
| `backend.load_csv_with_encoding` | `tests/test_backend_encoding.py` (4) | UTF-8 정상, CP949 폴백 복원, 빈 파일 `ValueError`, 기존 래퍼 호환 |
| `backend.get_required_columns_guide` / `get_template_csv_bytes` | `tests/test_backend_guide.py` (4) | 검증 상수 일치, BOM·헤더 구성, 가상 PII 확인, 로더 왕복 통과 |
| `backend.initialize_chat` / `get_ai_reply` / ★`generate_chat_question_page` / ★`submit_chat_page` / ★`rewind_chat_to_page` / `submit_chat_answer` / `skip_chat_question` / `skip_whole_chat` | `tests/test_backend_conversation.py` (24) | 업무 중복 제거·빈/미지원 업무 `ValueError`, 미응답 슬롯만 질문·슬롯 없으면 LLM 미호출, 페이지당 5문항 상한·원본 불변, 답변·스킵 반영 후 다음 페이지, 잘못된 제출 `ValueError`, 되돌리기 시 입력 불변, 전체 스킵 부분 답변 기록 |
| `backend.generate_final_report` / `get_llm_summary_preview` / `_call_with_retry` / `_call_and_parse_llm_response` / `get_token_usage` / ★`_build_billing_summary` | `tests/test_backend_report.py` (15) | 빈 상태 폴백, 설문 답변 반영, PII 제거, 프리뷰 = 전송 일치, 파싱 실패 1회 재요청·원문 보존, RateLimit/Timeout 재시도, 토큰 누적, 부서별 집계·PII 제외·필수 열 누락 시 `{}` |
| `core.data_processing.clean_billing_csv` | `tests/test_clean_billing_csv.py` (9, 1 skip) | 정상 정제·월 환산, 빈 DF, `tx_id` 자동 발급, 오류 행 제외 경고, 필수 열 누락 `ValueError`, 부서명 통일·합산 |
| `core.data_processing.load_billing_csv` / `load_saas_catalog` / `mask_pii_data` | `tests/test_data_processing.py` (19) | 정상·헤더 전용·0바이트·파일 부재, 카탈로그 스키마/BOM/깨진 JSON 검증, PII 마스킹 정상·열 누락·빈 DF |
| ★`core.data_processing.load_static_json` | 직접 테스트 없음 | `test_backend_report.py`에서 대체 함수로 바꿔 호출 경로만 확인 → 15주차 직접 테스트 추가 (5-3) |
| `core.quant_analysis.calculate_seat_leakage` / `detect_duplicate_tags` | `tests/test_quant_analysis.py` (8) | 정상 누수, 0좌석·초과 사용자 경계, 중복 태그 케이스 5종 |
| `core.llm_utils.build_prompt_template` / `parse_and_validate_json` / ★`_split_system_and_user` / `call_llm_request` | `tests/test_llm_utils.py` (14) | 정상·잘못된 purpose·빈 상태 경계, 지시문/데이터 구분자 분리, 정상 JSON·코드펜스·잘못된 스키마·허용 외 DTO·`options` 타입, `slot_schema` 캐시 블록 유무, `system`/`user` 전송 |
| `core.pipeline.run_pipeline_from_data` | `tests/test_integration.py` (5) | 정제→분석→요약→LLM 파이프라인 종단 통합 2케이스 및 어댑터 검증 |
| **합계** | **9개 파일 102건** | **101 passed, 1 skipped** |

#### `simulate_cost_optimization` 테스트 (`tests/test_quant_analysis.py`)

| 구분 | 테스트 | 입력 | 기대 결과 |
| :---: | :--- | :--- | :--- |
| 정상 | `test_simulate_cost_optimization_builds_three_strategy_candidates` | 태그가 중복되는 서비스 여러 개 | 세 전략·키·도구 선택, 태그 보존, 좌석 정리 목록 확인 |
| 정상 | `test_simulate_cost_optimization_trims_seats_at_csv_unit_cost` | 좌석 10, 활성 사용자 6, 월 비용 100,000원 | 4석 감축, 좌석당 10,000원, 절감액 40,000원 |
| 정상 | `test_min_cost_keeps_tools_with_at_least_sixty_percent_active_users` | 중복 태그 도구 중 하나가 그룹 활성 사용자의 60% | 해당 도구는 더 저렴한 대체 도구가 있어도 `min_cost`에 유지 |
| 경계 | `test_simulate_cost_optimization_empty_df_returns_zero` | 빈 DataFrame | `current_monthly_cost_krw = 0`, 후보·가격 시뮬레이션 빈 리스트 |
| 예외 | `test_simulate_cost_optimization_requires_seat_count` | `seat_count` 누락 | `KeyError` |

---

## 부록. 15주차 구현 계획 · Plan B · 보안 · Sign-off 이력

### 부록 1. 15주차 기능 단위 역할 분담 및 PR 규칙

수직 분할(UI/백엔드 분리)을 지양하고 **Must 기능 단위**로 담당을 나누며, `main` 직접 커밋을 금지하고 **`기능 브랜치 → PR(프롬프트 이력 링크 포함) → 타 팀원 1인 이상 리뷰 승인 → 병합`** 규칙을 적용한다. *(14주차에 이미 `main` 브랜치 PR 1명 승인 보호 규칙 활성화 완료)*

| 담당자 | 15주차 핵심 담당 (Must 기능 단위) | 교차 리뷰 담당 |
| :--- | :--- | :--- |
| **강규민 (PM)** | **Must 3 통합 & 릴리즈 총괄**: `simulate_cost_optimization()` 결과를 `backend.py`·`app.py` 파이프라인에 연결, 배포 환경(`LLM_MODEL=claude-sonnet-4-6`) 최종 검증 및 16주차 발표·라이브 시연 총괄 | 차세연 PR 리뷰 |
| **김서연** | **Must 2·3 리포트 UX 완성**: Must 3 추천 카드에 Python 계산 월 비용·절감액 렌더링 반영, `app.py` 요약문 **물결표(`~`) 취소선 이스케이프 1줄 패치** 적용 및 수동 E2E 검증 | 장형욱 PR 리뷰 |
| **차세연** | **Must 2 프롬프트·스키마 이중 잠금 & 회귀 검증**: `core/template.py` 리포트 상단 `summary` **개조식 불릿 지시** 반영, Anthropic **`output_config`(Structured Outputs) API 레벨 스키마 이중 잠금** 적용, `load_static_json` 직접 단위 테스트 추가 및 `pytest` 전체 일괄 검증 | 박지우 PR 리뷰 |
| **장형욱** | **Must 3 정량 가격 시뮬레이션 구현**: `core/quant_analysis.py`에 카탈로그 기반 조합별 비용·절감액 계산 함수(`simulate_cost_optimization()`) 구현 및 단위 테스트 4건(정상 2·경계 1·예외 1) 작성, Prompt Caching 안정화 | 김서연 PR 리뷰 |
| **박지우** | **Must 3 카탈로그 정합성 & 교차 테스트 검증**: 국내 스타트업 30개 SaaS 카탈로그 가격·태그 검수 보강, 타 팀 교차 테스트 대응, 시연 데이터(`demo_birds_45.csv`) 검증 및 `week15/` 최종 문서·회고 정리 | 강규민 PR 리뷰 |

### 부록 2. 리스크 대응 및 축소 계획 (Plan B)

| 리스크 상황 | 대응 계획 (Plan B) |
| :--- | :--- |
| **30개 SaaS 카탈로그 요금·태그 검수 지연** | 시연용 데이터(`demo_birds_45.csv`)에 등장하는 핵심 15~20개 SaaS를 우선 확정해 Must 3 계산을 완주하고, 나머지 도구는 추후 확장 대상으로 명시 |
| **Anthropic `output_config` 적용 또는 통합 브랜치 충돌 발생** | `output_config` 이슈 시 기존 `_validate_typed_dict_keys()` + 1회 재요청 방어 체계 유지. 마감 24시간 전까지 `pytest` + 실제 연동 통과 건만 `main` 반영하며, 미해결 시 검증 완료된 **14주차 배포 안정본**으로 즉시 롤백해 무중단 시연 보장 |
| **팀원 결원·일정 충돌 발생** | Must 3 계산 로직(형욱)과 카탈로그(지우) 지연 시 PM(규민)·세연이 페어로 인계하고, Should 항목(`st.data_editor` 체크표 등)을 즉시 제외해 Must 3개 완주에 집중 |

### 부록 3. 보안 체크리스트 설계 반영 확인 (5~13주차 연동)

- **API 키 보호**: `.env`는 `.gitignore` 제외, 클라우드 배포는 Streamlit `Secrets` 분리 관리, 전 팀원 `git log --all` 히스토리 검사 완료(`screenshots/week13/git_security_*.png`).
- **PII 차단**: `mask_pii_data()` 1차 마스킹 + `_strip_pii()` 2차 제거 + `get_llm_summary_preview()`로 화면 미리보기와 실제 LLM 전송 데이터 100% 일치 보장(`live_pii_check.png` 교차 확인).
- **입력·출력·인젝션 방어**: 확장자·인코딩·필수 열 9종·0행·10만 행 상한(`app.py`) 검증, `<<<USER_DATA>>>` 구분자 기준 `system`(지시) / `user`(`<데이터>` 감싼 요약) 역할 분리, `parse_and_validate_json()`(`_validate_typed_dict_keys` 재귀 검증) 통과 후 렌더링(임의 실행 금지).

### 부록 4. 14주차 대면 설계 리뷰(Sign-off) 보완 사항 반영 내역

| 일자 | 판정 결과 | 교수님 지적 / 보완 요청 사항 | 반영 내용 및 관련 커밋 |
| :---: | :---: | :--- | :--- |
| 2026-12-03 | 승인 (보완 사항 반영) | 1. 최종 추천 리포트 상단 요약 문단을 문장 대신 **짧은 항목(개조식)**으로 개선할 것<br>2. 최종 발표(12/22)에서 **배경→문제→해결→이득** 구조와 한 문장 서비스 소개를 명확히 하고, 깔끔한 PPT + 라이브 시연으로 준비할 것<br>3. 호평 요소(**JSON 기반 업무 규격화·LLM 통제, Python 사전 필터링, 토큰 절감 및 압축 정보 전달**)를 별도 슬라이드로 강조할 것 | 1. **[14주차 문서 반영]** `FinalReport["summary"]` 타입(`str`) 유지 + 15주차 `core/template.py` 개조식 불릿 지시 및 `app.py` 물결표(`~`) 취소선 이스케이프 1줄 패치 계획을 1장·2장·부록 1에 명문화 (`docs/week14-final` PR)<br>2. **[15~16주차 반영]** 15주차 구현 완료 후 16주차 발표 PPT에 배경·문제·이득 도입부와 JSON 통제·토큰 절감 아키텍처 단독 슬라이드 반영 예정 |