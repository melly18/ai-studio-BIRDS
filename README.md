# 🦅 BIRDS: 스타트업 업무 프로세스 기반 SaaS 정밀 감사 및 추천 AI 솔루션

> **AI 오케스트레이션 스튜디오 — 15주차 최종 MVP 완성·코드 프리즈 완료 (`pytest 126 passed, 1 skipped`) · 실제 Claude API 연동 · Must 3 비용 시뮬레이션 배포 중**

* **공식 배포 URL (Streamlit Community Cloud)**: [https://birds-stackfit.streamlit.app/](https://birds-stackfit.streamlit.app/)
* **핵심 검증 가설 (Lean Startup MVP)**:
  > *"우리 앱은 **[중소 스타트업 경영지원·운영 담당자]**가 **[부서별 법인카드 SaaS 구독의 유휴 좌석 누수와 중복 결제를 파악하지 못하는 문제]**를 겪을 때, **[결제 CSV 정량 감사 대시보드와 업무 맥락 기반 AI 역질문]**으로 **[월간 낭비 비용을 즉시 식별하고 도구 최적화 근거를 확보하는 가치]**를 얻을 수 있다는 가설을 검증한다."*

---

## 📂 주차별 제출물 안내 (13~15주차)

> ⚠️ **실행 코드 위치 안내**: `app.py`, `backend.py`, `core/`, `data/`, `tests/`, `requirements.txt`는 Streamlit Community Cloud 배포(`https://birds-stackfit.streamlit.app/`) 및 `pytest` 실행 경로 유지를 위해 저장소 루트에 위치합니다.

| 주차 | 제출 폴더 | 주요 포함 산출물 |
| :---: | :--- | :--- |
| **13주차** | [`week13/`](./week13/) | 라이브 배포 링크, 실제 Claude API 연동 과정 기록·토큰 리포트(`WEEK13_PROCESS_REPORT.md`), 보안 최종 감사 9항목(`security_checklist.md`), 배포·보안 검증 캡처 |
| **14주차** | [`week14/`](./week14/) *(원본 동기화: [`docs/FINAL_DESIGN.md`](./docs/FINAL_DESIGN.md))* | 최종 상세 설계 문서 v2.0(`FINAL_DESIGN.md`), 종합 시퀀스 플로우차트(`flowchart_final.png`), AI 과정 기록 링크 |
| **15주차** | [`week15/`](./week15/) | 최종 MVP 배포 링크, `pytest` 일괄 통과 로그·캡처(`docs/pytest_result.log`, `docs/pytest_passed_126.png`), 통합·E2E 기록(`docs/INTEGRATION_TEST_LOG.md`), 교차 테스트 트리아지(`docs/CROSS_TEST_TRIAGE.md`), 최종 보안 체크리스트(`security_checklist.md`) |

---

## 1. 앱 실행 방법 및 핵심 아키텍처 (13~14주차)

### 1-1. 로컬 및 배포 실행 방법
```bash
# 1. 의존성 패키지 설치
pip install -r requirements.txt

# 2. 환경변수 설정 (.env.example 참고하여 로컬 .env 생성, Git 커밋 금지)
# ANTHROPIC_API_KEY=여기에_본인_키_입력
# USE_MOCK=false
# LLM_MODEL=claude-haiku-5-5

# 3. Streamlit 대시보드 실행
streamlit run app.py

# 4. 단위·통합 테스트 실행 (USE_MOCK=true 기준 126 passed, 1 skipped / 수집 127건)
pytest
```
* **클라우드 배포 환경 설정**: Streamlit Community Cloud(`App settings → Secrets`)에 TOML 형식으로 `ANTHROPIC_API_KEY`와 `USE_MOCK = "false"`를 분리 등록하여, 코드와 저장소에 API 키를 포함하지 않고 실제 Claude API 연동 모드로 동작합니다.

### 1-2. UI-백엔드 분리, 상태 관리 및 실제 Claude API 연동
* **계층 분리**: `app.py`에는 `pandas` 직접 가공 코드가 없으며, 모든 파일 로드·정제·필터링·KPI·차트·설문·리포트 호출은 파사드 모듈인 [`backend.py`](./backend.py)를 거쳐 [`core/`](./core/) 핵심 엔진(`data_processing`, `quant_analysis`, `template`, `llm_utils`, `schema`, `pipeline`)에 위임합니다.
* **상태 관리 (`st.session_state`)**: `st.session_state` 전체 키 26종과 역질문 팝업 동적 키 6종으로 Rerun 시 CSV 재분석·LLM 재호출 방지, 파일 교체 시 상태 초기화, 팝업 설문 페이지·되돌리기 상태를 관리합니다.
  * 최신 종합 시퀀스 플로우차트 및 전체 키 명세: [`docs/FINAL_DESIGN.md` (4장)](./docs/FINAL_DESIGN.md) / [`docs/flowchart_final.png`](./docs/flowchart_final.png)
* **실제 Claude API 연동 및 14주차 토큰·UX 고도화**:
  * **1라운드 0토큰 업무 선택 + 팝업(`@st.dialog`) 객관식 설문**: 주 업무(P1~P5) 선택까지 LLM을 호출하지 않고, 이후 미응답 슬롯에 대해 페이지당 최대 5문항 객관식(`options` + 기타 직접 입력)과 이전 페이지 되돌리기(0토큰)를 지원합니다.
  * **Prompt Caching 및 초압축 요약**: `data/slot_schema.json`을 `system` 첫 블록에 배치해 `cache_control: ephemeral`을 적용(2회차 이후 약 6,790~6,803토큰 캐시 적중)하고, `<<<USER_DATA>>>` 구분자로 지시문과 데이터를 분리하며 부서별 초압축 비용 요약(`billing_summary`)을 전달합니다.
  * **PII 미전송 보장**: `get_llm_summary_preview()`가 원시 CSV 행과 `card_holder_pii`를 재귀 제거하며, 화면 하단 미리보기와 실제 LLM 전송 데이터가 100% 일치합니다.

### 1-3. 방어적 UX 및 장애 대응 현황
1. **업로드 전 가이드 및 중단(`st.info` + `st.stop`)**: 미업로드 시 필수 열 9종 안내 표와 가상 템플릿 CSV 다운로드 버튼을 표시하고 실행을 대기합니다.
2. **한글 인코딩 자동 복구(`st.warning`)**: UTF-8 실패 시 `seek(0)` 후 CP949로 재시도하며, CP949로 읽은 경우 Rerun 이후에도 경고 배너를 유지합니다.
3. **손상·필수 열 누락·0행·10만 행 초과 CSV 방어(`st.error` + `st.stop`)**: 빈 파일, 0행 CSV(`data/test_data/test_empty_rows.csv`), 10만 행 초과(`app.py`), 파싱 오류, 필수 컬럼 누락(`ValueError`/`KeyError`), 카탈로그 누락(`FileNotFoundError`) 시 상태를 초기화하고 원인 안내 후 안전하게 중단합니다.
4. **LLM 네트워크 단절·응답 지연·파싱 실패 방어 (`core/llm_utils.py`, `backend.py`)**:
   * `anthropic.Anthropic(timeout=anthropic.Timeout(60.0, connect=5.0), max_retries=0)`으로 연결 제한 5초·응답 대기 60초를 적용하고 SDK 중복 재시도를 비활성화했습니다.
   * `_call_with_retry()`는 `RateLimitError`·`APITimeoutError` 발생 시 **최초 1회 + 1초 대기 후 1회 재시도(`max_retries=2`)**를 수행하며, JSON 파싱·스키마 위반 시 1회 자동 재요청 후에도 실패하면 원문을 보존하고 Traceback 없이 안내 메시지와 `다시 시도` 버튼을 제공합니다.

---

## 2. 14주차 최종 상세 설계 문서 & 13주차 보안 감사·증빙

- **15주차 최종 MVP 무결성 증빙 및 보안 감사**: [`week15/README.md`](./week15/README.md)
  - 자동화 테스트 전체 통과: [`docs/pytest_result.log`](./docs/pytest_result.log) · [`docs/pytest_passed_126.png`](./docs/pytest_passed_126.png) (`126 passed, 1 skipped`)
  - 통합·E2E 스모크 테스트 기록: [`docs/INTEGRATION_TEST_LOG.md`](./docs/INTEGRATION_TEST_LOG.md)
  - 교차 테스트 12건 트리아지 및 조치 내역(T-01~T-09 전량 반영): [`docs/CROSS_TEST_TRIAGE.md`](./docs/CROSS_TEST_TRIAGE.md)
  - 15주차 최종 보안 체크리스트 마킹본(8항목·점검자·일자 명기): [`security_checklist.md`](./security_checklist.md)
* **14주차 최종 상세 설계 문서 (v2.0)**: [`docs/FINAL_DESIGN.md`](./docs/FINAL_DESIGN.md) (동기화 사본: [`week14/FINAL_DESIGN.md`](./week14/FINAL_DESIGN.md))
  * 1장 문제 정의서·V1→V2 변경 이력·스코프 락 / 2장 3계층 모듈 분해도·정보 은닉 표 / 3장 Must 전 함수 시그니처·Must 3 선설계·JSON 스키마 계약 / 4장 종합 시퀀스 플로우차트(`flowchart_final.png`)·`session_state` 키 표 / 5장 E2E·회귀·실패 방어 시나리오 및 `pytest` 102건 매핑표 / 부록(15주차 역할·Plan B·보안·12/03 대면 리뷰 반영)
* **13주차 과정 기록 · 토큰 사용 리포트 · 한계 정리**: [`docs/WEEK13_PROCESS_REPORT.md`](./docs/WEEK13_PROCESS_REPORT.md) (`week13/` 동기화)
* **통합 보안 점검표 (5~13주차, 13주차 보안 감사 9항목 완료)**: [`security_checklist.md`](./security_checklist.md) (`week13/` 동기화)
* **13주차 증빙 스크린샷 (`screenshots/week13/`, 총 12건)**:
  * **Git 전체 히스토리 보안 검사 (팀원 5명 전원)**: `git_security_gyumin.png`, `git_security_hyungwuk.png`, `git_security_jiwoo.png`, `git_security_seoyeon.png`, `git_security_seyeon.png`
    * `"sk-ant"` 검색 시 검출된 커밋 `0e08c6f` 1건은 [`ai_log/gyumin_log.md`](./ai_log/gyumin_log.md)에 기록된 검사 명령어 문자열(`-S "sk-ant"`)로, 실제 API 키 노출에 해당하지 않습니다.
  * **실제 Claude 연동 및 PII 미전송 검증**: [`screenshots/week13/live_pii_check.png`](./screenshots/week13/live_pii_check.png) — 하단 `🔒 LLM 전송 데이터 미리보기 (보안·디버깅)`을 통해 원시 CSV 행과 `card_holder_pii`가 제거되고 집계 요약만 전송됨을 확인했습니다.
  * **입력 검증·실패 방어 실테스트 (6건)**:
    * 배포 URL 입력 검증: `deploy_fail_missing_col.png`, `deploy_fail_empty_rows.png`
    * 로컬 API·네트워크 단절 및 재연결 복구: `local_fail_api_error.png`, `local_fail_wifi_off.png`, `local_fail_wifi_drop_midcall.png`, `local_fail_wifi_reconnect.png`

---

## 3. 과제 산출물 및 팀원별 기여 내역

* **대시보드 메인 UI / 백엔드 파사드**: [`app.py`](./app.py), [`backend.py`](./backend.py)
* **핵심 엔진 모듈 (`core/`)**: [`data_processing.py`](./core/data_processing.py), [`quant_analysis.py`](./core/quant_analysis.py), [`template.py`](./core/template.py), [`llm_utils.py`](./core/llm_utils.py), [`schema.py`](./core/schema.py), [`pipeline.py`](./core/pipeline.py)
* **14주차 최종 상세 설계 문서 & 플로우차트**: [`docs/FINAL_DESIGN.md`](./docs/FINAL_DESIGN.md), [`docs/flowchart_final.png`](./docs/flowchart_final.png), [`week14/`](./week14/)
* **13주차 과정 기록·토큰 리포트**: [`docs/WEEK13_PROCESS_REPORT.md`](./docs/WEEK13_PROCESS_REPORT.md), [`week13/`](./week13/)
* **AI 통제·과정 기록 아카이브**: [`ai_log/`](./ai_log/) ([강규민](./ai_log/gyumin_log.md), [차세연](./ai_log/chaseyeon_log.md), [박지우](./ai_log/jiwoo_log.md), [김서연](./ai_log/seoyeon_log.md), [장형욱](./ai_log/hyungwuk_log.md))
* **통합 보안 점검표 및 13주차 증빙**: [`security_checklist.md`](./security_checklist.md), [`screenshots/week13/`](./screenshots/week13/)
* **교차 테스트 피드백 반영 리포트 (12주차)**: [`FEEDBACK_LOG.md`](./FEEDBACK_LOG.md)
* **`st.session_state` 초기 설계 및 팀 표준 스키마**: [`docs/session_state_design.md`](./docs/session_state_design.md), [`docs/schema.md`](./docs/schema.md), [`data/slot_schema.json`](./data/slot_schema.json)
* **테스트 및 검증 기록**: [`tests/`](./tests/), [`docs/pytest_result.log`](./docs/pytest_result.log), [`result_captures/`](./result_captures/)

| 담당자 | 10~12주차 핵심 기여 | 13주차 실제 API 연동 · 보안 · 검증 기여 | 14주차 고도화 · 최종 설계 문서(v2.0) 기여 | 15주차 최종 MVP 완성 · 교차 테스트 · 검증 기여 |
| :--- | :--- | :--- | :--- | :--- |
| **강규민** | `pipeline.py` 통합, `backend.py` 파사드 골격, 피드백 3단계 분류·`session_state` 초안·`README.md` 통합 | Streamlit Cloud `Secrets` 설정·실제 Claude 전환, 배포 E2E·PII 미전송 검증(`live_pii_check.png`), `git log` 보안 검사 | 14주차 릴레이 총괄 및 C1·C2 PR 검수·머지, `FINAL_DESIGN.md` 1장·4장·부록 최종 병합, 루트 `week13/14/15/` 제출 폴더 및 `README.md` 정비 | 설문 12문항 간소화·`must_keep`·핵심 14문항 복수 선택·Must 3 리포트 UI 통합(PR #18), 시뮬레이션 보완·PR 검수·머지(PR #21), `demo_startup_a.csv`·최종 문서·릴리즈 총괄 |
| **차세연** | `docs/schema.md`, 업로더·인코딩·오입력 방어, 파일 교체 리셋·필수 열 9종 표·CP949 경고 | 배포·로컬 실패 방어 실테스트(캡처 6건, `test_empty_rows.csv`), 타임아웃(5초/60초)·재시도 일원화(`max_retries=2`), `git log` 보안 검사 | `options` 스키마·프롬프트·`<<<USER_DATA>>>` system/user 분리·`billing_summary` 초압축·리포트 내부 코드 노출 방지 구현, `FINAL_DESIGN.md` 3장 현행화(C1) | 교차 테스트 트리아지 표 작성(PR #13), 리포트 프롬프트 개편·개조식 요약·`seat_trims` 인용(PR #19), `load_static_json` 테스트(PR #20), `CandidateSet`·`output_config` 실 API 검증(PR #22) |
| **박지우** | `clean_billing_csv` 정제, 부서명 통일(`normalize_department`), 사이드바 필터·KPI·`help` 툴팁, `FEEDBACK_LOG.md` | `backend.py` 최종 리포트·PII 제거 프리뷰·토큰 usage 헬퍼(`test_backend_report.py`), `WEEK13_PROCESS_REPORT.md` 작성, `git log` 보안 검사 | `FINAL_DESIGN.md` 2장 모듈 분해도·5장 통합/회귀 테스트 및 `pytest` 102건 매핑표·`demo_birds_45.csv` 실측 검증 반영(C2) | 1억 이상 KPI 금액 축약+원금액 툴팁 방어(PR #16), 15주차 최종 보안 감사 및 E2E 통합 테스트 실행 기록(`INTEGRATION_TEST_LOG.md`) 검증 |
| **김서연** | `llm_utils.py` Mock·검증, 차트·한글 컬럼명 표, Mock 챗봇 UI·상태 연동 | Mock 분기 순서 수정, 최종 리포트 카드·LLM 전송 미리보기 UI, 예외별 안내·재시도 UX, 토큰 실측·`git log` 보안 검사 | `@st.dialog` 팝업 객관식 설문·되돌리기 UI 구현 및 챗봇 테스트 24건 추가(`pytest 101건`), `main` PR 보호 설정, `flowchart_final.png`·`session_state` 키 표 작성(B2) | Altair 차트 정렬 수정(PR #12), 극단 이상치 차트 스케일 가드 및 회귀 테스트 구현(PR #15), 최종 발표자료 디자인 프레임워크 제작 |
| **장형욱** | `quant_analysis.py`, 통합 테스트·배포 보안 감사(`security_checklist.md`) | Streamlit Community Cloud 배포 세팅, `git log` 보안 검사 및 13주차 보안 감사 체크리스트 9항목 갱신 | `slot_schema.json` Prompt Caching 적용, Must 3 `simulate_cost_optimization()` 카탈로그 가격·절감액 시뮬레이션 선설계 및 단위 테스트 초안 작성(B1) | 내부 질문 코드 후처리 제거(`remove_internal_codes`, PR #14·#17), Must 3 `simulate_cost_optimization` 3전략 시뮬레이션 엔진 구현(PR #21) |

| 담당자 | 10~12주차 핵심 기여 | 13주차 실제 API 연동 · 보안 · 검증 기여 | 14주차 고도화 · 최종 설계 문서(v2.0) 기여 |
| :--- | :--- | :--- | :--- |
| **강규민** | `pipeline.py` 통합, `backend.py` 파사드 골격, 피드백 3단계 분류·`session_state` 초안·`README.md` 통합 | Streamlit Cloud `Secrets` 설정·실제 Claude 전환, 배포 E2E·PII 미전송 검증(`live_pii_check.png`), `git log` 보안 검사 | 14주차 릴레이 총괄 및 C1·C2 PR 검수·머지, `FINAL_DESIGN.md` 1장·4장·부록(12/03 Sign-off 반영) 최종 병합, 루트 `week13/14/15/` 제출 폴더 및 `README.md` 정비 |
| **차세연** | `docs/schema.md`, 업로더·인코딩·오입력 방어, 파일 교체 리셋·필수 열 9종 표·CP949 경고 | 배포·로컬 실패 방어 실테스트(캡처 6건, `test_empty_rows.csv`), 타임아웃(5초/60초)·재시도 일원화(`max_retries=2`), `git log` 보안 검사 | `options` 스키마·프롬프트·`<<<USER_DATA>>>` system/user 분리·`billing_summary` 초압축·리포트 내부 코드 노출 방지 구현, `FINAL_DESIGN.md` 3장 함수 명세·Must 3 선설계 현행화(C1) |
| **박지우** | `clean_billing_csv` 정제, 부서명 통일(`normalize_department`), 사이드바 필터·KPI·`help` 툴팁, `FEEDBACK_LOG.md` | `backend.py` 최종 리포트·PII 제거 프리뷰·토큰 usage 헬퍼(`test_backend_report.py`), `WEEK13_PROCESS_REPORT.md` 작성, `git log` 보안 검사 | `FINAL_DESIGN.md` 2장 모듈 분해도(`template.py`·정보 은닉 표)·5장 통합/회귀 테스트 및 `pytest` 102건 매핑표·`demo_birds_45.csv` 실측 검증 반영(C2) |
| **김서연** | `llm_utils.py` Mock·검증, 차트·한글 컬럼명 표, Mock 챗봇 UI·상태 연동 | Mock 분기 순서 수정, 최종 리포트 카드·LLM 전송 미리보기 UI, 예외별 안내·재시도 UX, 토큰 실측·`git log` 보안 검사 | `@st.dialog` 팝업 객관식 설문·되돌리기 UI 구현 및 챗봇 테스트 24건 추가(`pytest 101건`), `main` PR 승인 보호 규칙 설정, 종합 시퀀스 플로우차트(`flowchart_final.png`)·`session_state` 전체 키 표 작성(B2) |
| **장형욱** | `quant_analysis.py`, 통합 테스트·배포 보안 감사(`security_checklist.md`) | Streamlit Community Cloud 배포 세팅, `git log` 보안 검사 및 13주차 보안 감사 체크리스트 9항목 갱신 | `slot_schema.json` Prompt Caching 적용, Must 3 `simulate_cost_optimization()` 카탈로그 가격·절감액 시뮬레이션 선설계 및 단위 테스트 케이스 초안 작성(B1) |

---

## 4. 프로젝트 배경 및 이전 주차 아카이브

### 4-1. 기존 ERP 대비 BIRDS 차별화
| 비교 기준 | 기존 중소·중견 ERP (더존 WEHAGO, SAP B1 등) | BIRDS (SaaS 정밀 감사 & 프로세스 기반 추천 AI) |
| :--- | :--- | :--- |
| **핵심 목적** | 세금계산서, 전표, 급여 등 **법적·재무적 사후 기록(System of Record)** | 실제 업무 워크플로우 기반 **SaaS 비용 누수 탐지 및 최적화(System of Intelligence)** |
| **데이터 처리 수준** | 법인카드 결제 총액을 `지급수수료(소프트웨어)` 계정 하나로 사후 집계 | 별칭(Alias)을 카탈로그와 매칭해 **결제 좌석(`seat_count`) 대비 실사용자(`active_users`) 누수액** 정밀 산출 |
| **업무 맥락 파악** | 해당 SaaS가 어떤 업무 프로세스에 쓰이는지 파악 불가 | **5대 업무 프로세스(P1~P5)** 및 **결측 변수(Slot)** 설계도를 기반으로 LLM이 도입 맥락 역질문 |
| **관계 정의** | 코어 재무·인사 인프라 | ERP가 보지 못하는 SaaS 운영 사각지대를 보완하고 ERP 모듈과 버티컬 SaaS의 중복까지 진단 |

### 4-2. 10주차 교차 코드 리뷰 반영 내역
| 번호 | 리뷰 대상 모듈 | 수신한 리뷰 코멘트 요지 | 수용/보류 판단 및 사유 | 반영 내역 및 관련 커밋 |
| :---: | :--- | :--- | :--- | :--- |
| 1 | `core/quant_analysis.py` | 1) `detect_duplicate_tags` 반환 스키마·docstring 불일치, 2) 카탈로그 태그 순서 유실, 3) 3중 중첩 완화 | **부분 수용 (1·3번 수용, 2번 보류)** — `DuplicatePair` TypedDict·docstring을 실제 반환 구조(`dict`/`set`)와 일치시키고 `itertools.combinations` 및 `_extract_string_list` 헬퍼로 중첩 완화. 2번은 하위 모듈(`pipeline.py`, `backend.py`) 및 기존 테스트의 `set` 계약 호환을 위해 보류. | 커밋 해시: `000cff9` |

### 4-3. 이전 주차 아카이브 문서
* **9~10주차 프롬프트 원문 및 결함 수정 로그**: [`docs/prompt_log.md`](./docs/prompt_log.md)
* **팀원별 구현 함수 및 체크리스트**: [`docs/assignment_checklist.md`](./docs/assignment_checklist.md)
* **역질문 프롬프트 템플릿 초안**: [`prompts/question_template.md`](./prompts/question_template.md)