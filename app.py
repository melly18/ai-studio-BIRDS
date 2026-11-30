"""BIRDS SaaS 비용 누수 및 중복 구독 진단 대시보드 (Streamlit UI)."""

import json

import streamlit as st

import backend

# [규칙 1] 페이지 기본 환경 설정은 반드시 첫 번째 Streamlit 명령이어야 함
st.set_page_config(
    page_title="BIRDS - SaaS 비용 최적화 대시보드",
    page_icon="🦅",
    layout="wide",
)

# [규칙 2] st.session_state 표준 초기화 프로토콜 (Rerun 시 데이터 유실 및 재연산 방지)
if "audit_result" not in st.session_state:
    st.session_state.audit_result = None

if "uploaded_file_id" not in st.session_state:
    st.session_state.uploaded_file_id = None

# 업로드 파일을 실제로 읽은 인코딩("utf-8"/"cp949"). 필터 Rerun 후에도 경고 유지용
if "detected_encoding" not in st.session_state:
    st.session_state.detected_encoding = None

if "chat_state" not in st.session_state:
    st.session_state.chat_state = None

if "chat_history" not in st.session_state:
    st.session_state.chat_history = []

if "chat_finished" not in st.session_state:
    st.session_state.chat_finished = False

if "chat_audit_context" not in st.session_state:
    st.session_state.chat_audit_context = None

if "final_report" not in st.session_state:
    st.session_state.final_report = None

if "pending_llm_operation" not in st.session_state:
    st.session_state.pending_llm_operation = None

if "llm_error_message" not in st.session_state:
    st.session_state.llm_error_message = None

if "llm_raw_response" not in st.session_state:
    st.session_state.llm_raw_response = None

# 사이드바 필터 위젯(key)의 기본값. 파일 교체 시 이 값으로 되돌린다.
FILTER_DEFAULTS = {"dept_filter": "전체", "cycle_filter": "전체"}
for _key, _default in FILTER_DEFAULTS.items():
    if _key not in st.session_state:
        st.session_state[_key] = _default

st.title("🦅 BIRDS SaaS 비용 누수 & 중복 구독 진단 대시보드")
st.caption("스타트업 결제 내역 CSV를 업로드하면 부서별 SaaS 비용 누수와 중복 도구를 즉시 진단합니다.")


def _format_llm_error(exc: Exception) -> str:
    if isinstance(exc, backend.anthropic.RateLimitError):
        return "요청이 너무 많습니다. 잠시 후 다시 시도해 주세요."
    if isinstance(exc, backend.anthropic.APITimeoutError):
        return "AI 응답이 지연되었습니다. 다시 시도해 주세요."
    if isinstance(exc, backend.anthropic.APIConnectionError):
        return "네트워크 연결을 확인한 후 다시 시도해 주세요."
    if isinstance(exc, (json.JSONDecodeError, ValueError)):
        return f"AI 응답 오류입니다. 다시 시도해 주세요. 상세 정보: {exc}"
    return f"예상치 못한 오류가 발생했습니다. 다시 시도해 주세요. ({type(exc).__name__}: {exc})"


def _execute_llm_operation(operation: dict, initial_audit_data=None) -> bool:
    try:
        kind = operation["kind"]
        if kind == "audit":
            if initial_audit_data is None:
                raw_df, encoding = backend.load_csv_with_encoding(uploaded)
            else:
                raw_df, encoding = initial_audit_data
            audit_result = backend.run_audit_from_df(raw_df)
            st.session_state.audit_result = audit_result
            st.session_state.uploaded_file_id = operation["file_id"]
            st.session_state.detected_encoding = encoding
        elif kind == "report":
            st.session_state.final_report = backend.generate_final_report(
                st.session_state.chat_state,
                st.session_state.chat_audit_context,
            )
        elif kind == "answer":
            result = backend.submit_chat_answer(
                st.session_state.chat_state,
                operation["answer"],
                operation["question"],
                st.session_state.chat_audit_context,
            )
            st.session_state.chat_state = result["state"]
            st.session_state.chat_finished = result["finished"]
            st.session_state.chat_history.append({
                "role": "user",
                "content": operation["answer"],
            })
            if result["next_question"] is not None:
                st.session_state.chat_history.append({
                    "role": "assistant",
                    "content": result["next_question"]["question"],
                })
        elif kind == "skip_question":
            result = backend.skip_chat_question(
                st.session_state.chat_state,
                operation["question"],
                st.session_state.chat_audit_context,
            )
            st.session_state.chat_state = result["state"]
            st.session_state.chat_finished = result["finished"]
            st.session_state.chat_history.append({
                "role": "system",
                "content": "이 질문을 건너뛰었습니다.",
            })
            if result["next_question"] is not None:
                st.session_state.chat_history.append({
                    "role": "assistant",
                    "content": result["next_question"]["question"],
                })
        else:
            raise ValueError(f"지원하지 않는 LLM 작업입니다: {kind}")
    except Exception as exc:
        if (
            operation["kind"] == "audit"
            and isinstance(exc, (ValueError, KeyError, FileNotFoundError))
            and not isinstance(exc, backend.LLMResponseError)
        ):
            raise
        st.session_state.pending_llm_operation = operation
        st.session_state.llm_error_message = _format_llm_error(exc)
        st.session_state.llm_raw_response = (
            exc.raw_response if isinstance(exc, backend.LLMResponseError) else None
        )
        return False

    st.session_state.pending_llm_operation = None
    st.session_state.llm_error_message = None
    st.session_state.llm_raw_response = None
    return True


def _start_llm_operation(kind: str, status: str, **operation_data) -> None:
    operation = {"kind": kind, **operation_data}
    st.session_state.pending_llm_operation = operation
    st.session_state.llm_raw_response = None
    with st.spinner(
        f"{status} 요청 제한 또는 응답 지연 시 잠시 대기 후 자동 재시도합니다."
    ):
        _execute_llm_operation(operation)
    st.rerun()


def _render_llm_retry_button(key: str) -> None:
    st.error(st.session_state.llm_error_message)
    if st.session_state.llm_raw_response is not None:
        st.caption("재요청 후에도 파싱되지 않은 AI 응답 원문")
        st.code(st.session_state.llm_raw_response)
    if st.button("다시 시도", key=key, type="primary"):
        operation = st.session_state.pending_llm_operation
        st.session_state.llm_raw_response = None
        with st.spinner(
            "요청을 다시 시도합니다. 요청 제한 또는 응답 지연 시 잠시 대기합니다."
        ):
            _execute_llm_operation(operation)
        st.rerun()


# =====================================================================
# [TODO: UI B1 - 차세연 님 작업 구역]
# 1. st.file_uploader로 CSV 업로드 받기
# 2. uploaded is None 이면 st.info 안내 메시지 출력 후 st.stop() 호출
# 3. 새로운 파일 업로드 시 backend.load_csv_with_encoding(uploaded) 및
#    backend.run_audit_from_df(raw_df)를 호출해 st.session_state.audit_result 에 저장
# 4. 잘못된 CSV(ValueError, KeyError) 발생 시 st.error 안내 후 st.stop() 방어
# =====================================================================

def reset_upload_state() -> None:
    """업로드 상태 리셋 (3단계 프로토콜의 '쓰기').

    최초 1회 초기화는 상단 `if "키" not in st.session_state:` 블록이 담당하고,
    이 함수는 파일 교체·제거·처리 실패 이벤트 시 이전 결과와 필터 선택을 비우는 용도다.
    반드시 사이드바 selectbox 생성 전에 호출해야 한다(위젯 생성 후 key 변경 시 예외).
    """
    st.session_state.audit_result = None
    st.session_state.uploaded_file_id = None
    st.session_state.detected_encoding = None
    st.session_state.chat_state = None
    st.session_state.chat_history = []
    st.session_state.chat_finished = False
    st.session_state.chat_audit_context = None
    st.session_state.final_report = None
    st.session_state.pending_llm_operation = None
    st.session_state.llm_error_message = None
    st.session_state.llm_raw_response = None
    for key, default in FILTER_DEFAULTS.items():
        st.session_state[key] = default

# 1. 입력: 파일 업로드
uploaded = st.file_uploader("결제 내역 CSV를 드래그 앤 드롭하세요", type="csv")

# 2. 가드: 업로드 전이면 안내 후 중단
if uploaded is None:
    reset_upload_state()  # 파일을 지운 경우 이전 결과가 남지 않도록 리셋
    st.info("결제 내역 CSV 파일을 업로드하면 SaaS 비용 진단이 시작됩니다.")
    with st.expander("📋 CSV 필수 열 9종 및 예시 형식", expanded=True):
        st.dataframe(
            backend.get_required_columns_guide(),
            hide_index=True,
            width="stretch",
        )
        st.caption("첫 행은 위 열 이름 헤더여야 하며, UTF-8 또는 CP949 인코딩을 지원합니다.")
        st.download_button(
            "⬇️ 템플릿 CSV 다운로드",
            data=backend.get_template_csv_bytes(),
            file_name="billing_template.csv",
            mime="text/csv",
        )
    st.stop()

# LLM 오류로 중단된 최초 업로드 분석은 CSV를 다시 처리하지 않고 해당 작업만 재시도한다.
pending_operation = st.session_state.pending_llm_operation
if pending_operation and pending_operation["kind"] == "audit":
    if pending_operation["file_id"] == uploaded.file_id:
        _render_llm_retry_button("retry_audit_llm")
        st.stop()
    st.session_state.pending_llm_operation = None
    st.session_state.llm_error_message = None

# 3. 처리: 새 파일일 때만 백엔드 파이프라인 실행 (필터 조작 등 Rerun 시 재연산 방지)
if st.session_state.uploaded_file_id != uploaded.file_id:
    reset_upload_state()  # 파일 교체 시 이전 결과·필터(dept/cycle)를 먼저 리셋
    try:
        with st.spinner(
            "결제 내역 분석 중입니다. 요청 제한 또는 응답 지연 시 "
            "지수 백오프로 대기 후 자동 재시도합니다."
        ):
            raw_df, encoding = backend.load_csv_with_encoding(uploaded)  # cp949 재시도 포함
            # 보안 체크리스트 5번: 빈 데이터·용량(행 수 상한) 검증
            if raw_df.empty:
                reset_upload_state()
                st.error("업로드한 CSV에 결제 내역 행이 없습니다.")
                st.stop()
            if len(raw_df) > 100_000:
                reset_upload_state()
                st.error("CSV 행 수가 허용 한도(100,000행)를 초과했습니다. 기간을 나눠 업로드해 주세요.")
                st.stop()
            operation = {"kind": "audit", "file_id": uploaded.file_id}
            st.session_state.pending_llm_operation = operation
            _execute_llm_operation(operation, (raw_df, encoding))
            st.rerun()
        st.session_state.uploaded_file_id = uploaded.file_id
        st.session_state.detected_encoding = encoding
    except (ValueError, KeyError) as exc:
        reset_upload_state()
        st.error(f"CSV 파일을 처리할 수 없습니다. 필수 컬럼과 형식을 확인해 주세요.\n\n상세: {exc}")
        st.stop()
    except FileNotFoundError:
        reset_upload_state()
        st.error("분석에 필요한 SaaS 카탈로그 파일을 찾을 수 없습니다. 관리자에게 문의하세요.")
        st.stop()

# 4. 결과 안내: 정상 업로드·검토 완료 표시 (Rerun 후에도 유지)
result = st.session_state.audit_result
if st.session_state.detected_encoding == "cp949":
    st.warning("인코딩을 CP949로 감지하여 읽었습니다.")
st.success(
    f"✅ '{uploaded.name}' 업로드 완료 · 검토 완료 — "
    f"유효 결제 내역 {result['row_count']:,}건 "
    f"(정제 중 제외·보정 {result['warning_count']:,}건)"
)


# =====================================================================
# [TODO: UI B2 - 박지우 님 작업 구역]
# 1. st.session_state.audit_result["clean_df"]를 가져와
#    backend.get_filter_options(clean_df)로 사이드바 필터 옵션 획득
# 2. st.sidebar.selectbox 로 부서/결제주기 필터 위젯 배치
# 3. backend.filter_and_summarize(clean_df, selected_dept, selected_cycle) 호출
# 4. st.columns(3) 및 st.metric 3종(총 월간 구독 비용, 유휴 좌석 수, 추정 낭비 금액) 출력
# =====================================================================
clean_df = st.session_state.audit_result["clean_df"]
options = backend.get_filter_options(clean_df)

selected_dept = st.sidebar.selectbox(
    "부서 선택",
    options["departments"],
    key="dept_filter",
)
selected_cycle = st.sidebar.selectbox(
    "결제 주기",
    options["billing_cycles"],
    key="cycle_filter",
    help=(
        "월간: 매달 결제하는 구독, 연간: 1년치를 한 번에 결제하는 구독입니다. "
        "연간 결제는 결제 금액 ÷ 12로 월 환산해 KPI와 차트에 합산합니다."
    ),
)
st.sidebar.caption(
    "선택한 부서·결제 주기는 상단 KPI, 비용·누수 차트, 상세 내역 표에 공통으로 적용됩니다."
)

summary = backend.filter_and_summarize(clean_df, selected_dept, selected_cycle)
filtered_df = summary["filtered_df"]

col1, col2, col3 = st.columns(3)

with col1:
    st.metric(
        "총 월간 구독 비용",
        f"{summary['total_cost']:,}원",
        help="필터링된 결제 내역의 월 환산 구독 비용 합계 (월간 = 결제 금액, 연간 = 결제 금액 ÷ 12)",
    )

with col2:
    st.metric(
        "유휴 좌석 수",
        f"{summary['wasted_seats']:,}",
        help=(
            "구매했지만 실제로 쓰지 않는 좌석 수입니다. "
            "결제 건별 (구매 좌석 수 − 활성 사용자 수)를 더하며, 음수는 0으로 처리합니다."
        ),
    )

with col3:
    st.metric(
        "월간 추정 낭비 금액",
        f"{summary['wasted_cost']:,}원",
        help=(
            "유휴 좌석에 매달 나가는 비용입니다. "
            "결제 건별 유휴 좌석 수 × (월간 구독 비용 ÷ 구매 좌석 수)를 더합니다. "
            "중복 구독과는 별개로 계산되므로, 중복이 0건이어도 유휴 좌석이 있으면 금액이 표시됩니다."
        ),
    )


# =====================================================================
# [TODO: UI B3 - 김서연 님 작업 구역]
# 1. st.tabs(["📊 비용·누수 차트", "📋 정제 데이터 및 진단 상세"]) 구성
# 2. 탭1: backend.get_chart_data(filtered_df) 호출 후 st.bar_chart 출력
# 3. 탭2: st.dataframe(filtered_df) 원본 표 출력 및
#    st.expander로 중복 의심 태그(duplicate_tags) / Mock LLM 역질문 표시
# =====================================================================

chart_tab, detail_tab, llm_tab = st.tabs(
    ["📊 비용·누수 차트", "📋 정제 데이터 및 진단 상세", "💡 AI와 진단하기"]
)

with chart_tab:
    chart_data = backend.get_chart_data(filtered_df)
    if chart_data.empty:
        st.info("선택한 필터에 해당하는 차트 데이터가 없습니다.")
    else:
        st.caption("본 차트는 :red[**월간 추정 낭비 금액**]이 높은 순으로 정렬되었으며, 서비스별 :blue[**총 비용**]과 :red[**낭비 금액**]을 함께 비교하여 보여줍니다.")
        if len(chart_data) > 10:
            show_all = st.toggle(
                f"전체 {len(chart_data)}개 서비스 모두 보기", value=False,
                help="상위 10개 서비스만 표시됩니다. 전체 서비스를 보려면 토글을 켜주세요."
                )
            display_data = chart_data if show_all else chart_data.head(10)
        else:
            display_data = chart_data

        st.bar_chart(
                    display_data,
                    x="서비스명",
                    y=["월간 구독 비용(원)", "월간 추정 낭비 금액(원)"],
                    y_label="금액(원)",
                    color=["blue", "red"],
                    horizontal=True,
                    sort=False,
                    stack=False,
                )

with detail_tab:
    st.subheader("전체 결제 내역")
    st.caption("전체 지출을 월 기준으로 파악할 수 있도록, 모든 결제 내역에 대해 '월간 구독 비용(원)' 항목이 추가되었습니다.")
    if filtered_df.empty:
        st.info("선택한 필터에 해당하는 결제 내역이 없습니다.")
    else:
        display_df = backend.rename_columns_for_display(filtered_df)
        st.dataframe(display_df, width="stretch")

    duplicate_tags = backend.get_duplicate_table(filtered_df)
    with st.expander(f"기능 중복 의심 {len(duplicate_tags)}건"):
        if duplicate_tags.empty:
            st.info("현재 이용 중인 서비스 간 기능 중복이 없습니다.")
        else:
            st.dataframe(duplicate_tags, width="stretch")

with llm_tab:
    if (
        st.session_state.pending_llm_operation
        and st.session_state.pending_llm_operation["kind"] != "audit"
    ):
        _render_llm_retry_button("retry_chat_llm")
        st.stop()
    elif st.session_state.chat_state is None:
        st.subheader("AI 어시스턴트와 함께하는 상세 진단")
        st.write("AI 어시스턴트의 질문에 답변하면서 상세 진단을 진행합니다. 질문에 답변하거나 건너뛰면 다음 질문이 제시되며, 모든 질문이 완료될 경우 분석 결과를 확인할 수 있습니다.")
        st.write("💡 진단을 시작하려면 아래 버튼을 눌러주세요.")
        st.caption("상세 진단은 필터링과 관계없이 전체 결제 내역을 기반으로 진행됩니다.")
        if backend.llm.USE_MOCK:
            st.info("이 챗봇은 실제 LLM이 아닌 모의(MOCK) LLM을 사용하여 동작합니다.")
        else:
            st.info("✅ 실제 Claude AI와 연동됩니다.")
        if st.button("진단 시작하기", type="primary"):
            chat = backend.initialize_chat(result, str(uploaded.file_id))
            st.session_state.chat_state = chat["state"]
            st.session_state.chat_history = chat["chat_history"]
            st.session_state.chat_audit_context = chat["audit_context"]
            st.session_state.chat_finished = False
            st.rerun()
    else:
        with st.container(height=336, border=False):
            for message in st.session_state.chat_history:
                role = message["role"]
                if role == "assistant":
                    with st.chat_message("assistant", avatar="🦅"):
                        st.markdown(message["content"])
                elif role == "user":
                    with st.chat_message("user", avatar="👤"):
                        st.markdown(message["content"])
                else:
                    st.caption(message["content"])
    
        state = st.session_state.chat_state
        questions = state.get("current_questions", [])
    
        if st.session_state.chat_finished or not questions:
            if state.get("end_reason") == "skipped":
                st.success("전체 프로세스를 스킵했습니다.")
            else:
                st.success("모든 질문에 대해 답변하셨습니다. 이제 분석 결과를 확인할 수 있습니다.")
            if st.session_state.final_report is None:
                if st.button("분석 결과 보러가기", type="primary", width="stretch"):
                    _start_llm_operation(
                        "report",
                        "최종 분석 결과를 생성하는 중입니다...",
                    )

            final_report = st.session_state.final_report
            if final_report is not None:
                st.subheader("최종 분석 결과")
                st.markdown(final_report["summary"])

                candidate_sets = final_report["candidate_sets"]
                if not candidate_sets:
                    st.info("현재 조건에 맞는 추천 후보가 없습니다.")
                for candidate in candidate_sets:
                    with st.container(border=True):
                        st.markdown(f"### {candidate.get('title', '추천 후보')}")
                        metric_columns = st.columns(3)
                        metrics = (
                            ("적합도", "fit_percent", "%"),
                            ("월 예상 비용", "monthly_cost_krw", "원"),
                            ("월 예상 절감액", "monthly_saving_krw", "원"),
                        )
                        for column, (label, key, suffix) in zip(metric_columns, metrics):
                            value = candidate.get(key)
                            if isinstance(value, (int, float)):
                                value_text = f"{value:,}"
                            else:
                                value_text = str(value) if value is not None else "정보 없음"
                            column.metric(label, f"{value_text}{suffix}")

                        for key, label in (
                            ("matching_reasons", "적합 이유"),
                            ("tradeoffs", "고려 사항"),
                            ("recommendations", "권장 사항"),
                        ):
                            items = candidate.get(key, [])
                            if items:
                                with st.expander(f"**{label}**"):
                                    for item in items:
                                        st.markdown(f"- {item}")
                        if candidate.get("approval_summary"):
                            st.info(candidate["approval_summary"])

            with st.expander("🔒 LLM 전송 데이터 미리보기 (보안·디버깅)", expanded=False):
                st.caption(
                    "최종 리포트 생성 시 LLM에 전달되는 분석 요약입니다. "
                    "원본 CSV 행은 포함되지 않으며 개인정보 키는 제거됩니다."
                )
                st.json(
                    backend.get_llm_summary_preview(
                        st.session_state.chat_audit_context
                    )
                )
            st.divider()
            if st.button("진단 기록 초기화"):
                st.session_state.confirm_chat_restart = True
        else:
            question = questions[0]
            answer_col, skip_col = st.columns([5, 1])
            with answer_col:
                answer = st.chat_input("LLM 질문에 대한 답변을 입력하세요")
            with skip_col:
                skipped = st.button("⏩ 스킵")
            if answer:
                _start_llm_operation(
                    "answer",
                    "답변을 반영하는 중입니다...",
                    answer=answer,
                    question=question,
                )
            if skipped:
                _start_llm_operation(
                    "skip_question",
                    "질문을 건너뛰는 중입니다...",
                    question=question,
                )
            whole_skip_col, reset_col = st.columns(2)
            with whole_skip_col:
                if st.button("전체 프로세스 스킵", width="stretch"):
                    st.session_state.confirm_whole_skip = True
            with reset_col:
                if st.button("진단 기록 초기화", width="stretch"):
                    st.session_state.confirm_chat_restart = True

@st.dialog("진단 기록 초기화", icon="⚠️")
def confirm_chat_restart() -> None:
    st.warning("이전 대화 기록과 입력한 답변이 모두 초기화됩니다.")
    if st.button("새로 시작하기", type="primary", width="stretch"):
        chat = backend.initialize_chat(result, str(uploaded.file_id))
        st.session_state.chat_state = chat["state"]
        st.session_state.chat_history = chat["chat_history"]
        st.session_state.chat_audit_context = chat["audit_context"]
        st.session_state.chat_finished = False
        st.session_state.final_report = None
        st.rerun()

@st.dialog("전체 프로세스 스킵", icon="⚠️")
def confirm_whole_skip() -> None:
    """전체 프로세스 스킵 최종 확인 팝업창"""
    st.markdown("### 상세 진단을 여기서 중단하시겠습니까?")
    st.warning("현재까지의 답변만으로 진단 결과를 분석합니다. 정보가 충분하지 않아 실제와 다르거나 부정확한 결과가 나올 수 있습니다.")
    confirm_col, cancel_col = st.columns([2, 1])
    with confirm_col:
        if st.button("모두 건너뛰기", type="primary", width="stretch"):
            result = backend.skip_whole_chat(st.session_state.chat_state)
            st.session_state.chat_state = result["state"]
            st.session_state.chat_finished = True
            st.session_state.chat_history.append({
                "role": "system",
                "content": "전체 프로세스를 스킵했습니다.",
            })
            st.rerun()
    with cancel_col:
        if st.button("취소", width="stretch"):
            st.rerun()

if st.session_state.pop("confirm_chat_restart", False):
    confirm_chat_restart()

if st.session_state.pop("confirm_whole_skip", False):
    confirm_whole_skip()