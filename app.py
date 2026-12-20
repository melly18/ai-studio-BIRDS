"""BIRDS SaaS 비용 누수 및 중복 구독 진단 대시보드 (Streamlit UI)."""

import json

import altair as alt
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

for _key, _default in {
    "survey_open": False,
    "survey_work_type": [],
    "survey_work_type_draft": [],
    "survey_work_type_selection": [],
    "survey_must_keep": [],
    "survey_must_keep_draft": [],
    "survey_must_keep_selection": [],
    "survey_pages": [],
    "survey_page_index": 0,
    "survey_history_open": False,
    "confirm_whole_skip_return_to_survey": False,
    "confirm_restart_return_to_survey": False,
    "chat_restart_page_index": None,
    "chat_restart_return_to_survey": False,
}.items():
    if _key not in st.session_state:
        st.session_state[_key] = _default

# 사이드바 필터 위젯(key)의 기본값. 파일 교체 시 이 값으로 되돌린다.
FILTER_DEFAULTS = {"dept_filter": "전체", "cycle_filter": "전체"}
for _key, _default in FILTER_DEFAULTS.items():
    if _key not in st.session_state:
        st.session_state[_key] = _default

st.title("🦅 BIRDS SaaS 비용 누수 & 중복 구독 진단 대시보드")
st.caption("스타트업 결제 내역 CSV를 업로드하면 부서별 SaaS 비용 누수와 중복 도구를 즉시 진단합니다.")


def _format_llm_error(exc: Exception) -> str:
    if isinstance(exc, backend.anthropic.RateLimitError):
        return "요청이 너무 많습니다. 30초 후 다시 시도해 주세요."
    if isinstance(exc, backend.anthropic.APITimeoutError):
        return "AI 응답이 지연되고 있습니다. 잠시 후 다시 시도해 주세요."
    if isinstance(exc, backend.anthropic.APIConnectionError):
        return "네트워크 연결을 확인한 후 다시 시도해 주세요."
    if isinstance(exc, (json.JSONDecodeError, ValueError)):
        return f"AI 응답 오류입니다. 다시 시도해 주세요."
    return f"예상치 못한 오류가 발생했습니다. 다시 시도해 주세요. ({type(exc).__name__})"

def _escape_tilde(text: object) -> str:
    """마크다운 렌더링 시 물결표(~)가 취소선으로 오작동하지 않도록 이스케이프한다."""
    return str(text).replace(r"\~", "~").replace("~", r"\~")

def _survey_answer_key(page_index: int, slot_id: str) -> str:
    return f"survey_answer_{page_index}_{slot_id}"


def _survey_skip_key(page_index: int, slot_id: str) -> str:
    return f"survey_skip_{page_index}_{slot_id}"


def _survey_choice_key(page_index: int, slot_id: str) -> str:
    return f"survey_choice_{page_index}_{slot_id}"


def _survey_other_key(page_index: int, slot_id: str) -> str:
    return f"survey_other_{page_index}_{slot_id}"


def _toggle_survey_skip(page_index: int, slot_id: str) -> None:
    key = _survey_skip_key(page_index, slot_id)
    st.session_state[key] = not st.session_state.get(key, False)


def _save_survey_page_draft() -> None:
    pages = list(st.session_state.survey_pages)
    if (
        st.session_state.chat_state is None
        or st.session_state.chat_finished
        or not pages
    ):
        return

    page_index = int(st.session_state.survey_page_index)
    if page_index != len(pages) - 1:
        return

    page = dict(pages[page_index])
    draft_answers = {}
    draft_choices = {}
    draft_other_answers = {}
    draft_skipped_slots = []
    saved_choices = page.get("draft_choices", {})
    saved_answers = page.get("draft_answers", {})
    saved_other_answers = page.get("draft_other_answers", {})
    saved_skips = set(page.get("draft_skipped_slots", []))

    for question in page["questions"]:
        slot_id = str(question["slot_id"])
        skip_key = _survey_skip_key(page_index, slot_id)
        skipped = st.session_state.get(skip_key, slot_id in saved_skips)
        if skipped:
            draft_skipped_slots.append(slot_id)

        raw_options = question.get("options")
        options = (
            [str(option) for option in raw_options]
            if isinstance(raw_options, list)
            else []
        )
        is_multi_select = bool(question.get("multi_select")) or (
            slot_id in backend.get_multi_select_slots()
        )
        if options and is_multi_select:
            choice_key = _survey_choice_key(page_index, slot_id)
            raw_selected = st.session_state.get(
                choice_key,
                saved_choices.get(slot_id, []),
            )
            selected_list = (
                [str(item) for item in raw_selected]
                if isinstance(raw_selected, (list, tuple))
                else ([str(raw_selected)] if raw_selected else [])
            )
            if selected_list:
                draft_choices[slot_id] = selected_list
                answer_parts: list[str] = []
                other_missing = False
                for selected_item in selected_list:
                    if selected_item == "기타":
                        other_key = _survey_other_key(page_index, slot_id)
                        other_answer = st.session_state.get(
                            other_key,
                            saved_other_answers.get(slot_id, ""),
                        )
                        cleaned_other = str(other_answer).strip()
                        if cleaned_other:
                            draft_other_answers[slot_id] = str(other_answer)
                            answer_parts.append(f"기타({cleaned_other})")
                        else:
                            other_missing = True
                    else:
                        answer_parts.append(selected_item)
                if answer_parts and not other_missing:
                    draft_answers[slot_id] = ", ".join(answer_parts)
        elif options:
            choice_key = _survey_choice_key(page_index, slot_id)
            choice = st.session_state.get(
                choice_key,
                saved_choices.get(slot_id),
            )
            if choice is not None:
                draft_choices[slot_id] = str(choice)
                if choice == "기타":
                    other_key = _survey_other_key(page_index, slot_id)
                    other_answer = st.session_state.get(
                        other_key,
                        saved_other_answers.get(slot_id, ""),
                    )
                    if other_answer:
                        draft_other_answers[slot_id] = str(other_answer)
                        cleaned_other = str(other_answer).strip()
                        if cleaned_other:
                            draft_answers[slot_id] = f"기타({cleaned_other})"
                else:
                    draft_answers[slot_id] = str(choice)
        else:
            answer_key = _survey_answer_key(page_index, slot_id)
            answer = st.session_state.get(
                answer_key,
                saved_answers.get(slot_id, ""),
            )
            if isinstance(answer, str) and answer.strip():
                draft_answers[slot_id] = answer.strip()

    page["draft_answers"] = draft_answers
    page["draft_choices"] = draft_choices
    page["draft_other_answers"] = draft_other_answers
    page["draft_skipped_slots"] = draft_skipped_slots
    pages[page_index] = page
    st.session_state.survey_pages = pages


def _survey_page_answer_text(page: dict, slot_id: str) -> str:
    if (
        slot_id in page.get("skipped_slots", [])
        or slot_id in page.get("draft_skipped_slots", [])
    ):
        return "스킵"
    choice = page.get("choices", {}).get(
        slot_id,
        page.get("draft_choices", {}).get(slot_id),
    )
    if isinstance(choice, list):
        other_answer = page.get("other_answers", {}).get(
            slot_id,
            page.get("draft_other_answers", {}).get(slot_id, ""),
        )
        parts = [
            (f"기타: {other_answer}" if other_answer else "기타 (내용 미입력)")
            if item == "기타"
            else str(item)
            for item in choice
        ]
        return ", ".join(parts) if parts else "답변 없음"
    if choice == "기타":
        other_answer = page.get("other_answers", {}).get(
            slot_id,
            page.get("draft_other_answers", {}).get(slot_id, ""),
        )
        return f"기타: {other_answer}" if other_answer else "기타 (내용 미입력)"
    if choice is not None:
        return str(choice)
    return (
        page.get("answers", {}).get(slot_id)
        or page.get("draft_answers", {}).get(slot_id)
        or "답변 없음"
    )


def _clear_survey_drafts_from(page_index: int) -> None:
    for key in list(st.session_state.keys()):
        if not key.startswith(
            ("survey_answer_", "survey_choice_", "survey_other_", "survey_skip_")
        ):
            continue
        parts = key.split("_", 3)
        if len(parts) > 2 and parts[2].isdigit() and int(parts[2]) >= page_index:
            st.session_state.pop(key, None)


def _rewind_survey_to_page(page_index: int) -> None:
    pages = list(st.session_state.survey_pages)
    if page_index < 0 or page_index >= len(pages):
        raise ValueError("초기화할 질문 페이지를 찾을 수 없습니다.")

    target_page = pages[page_index]
    restored_state = backend.rewind_chat_to_page(
        target_page["state_before"],
        target_page["questions"],
    )
    restarted_page = dict(target_page)
    restarted_page.update({
        "answers": {},
        "choices": {},
        "other_answers": {},
        "skipped_slots": [],
        "draft_answers": {},
        "draft_choices": {},
        "draft_other_answers": {},
        "draft_skipped_slots": [],
    })
    st.session_state.chat_state = restored_state
    st.session_state.chat_finished = False
    st.session_state.chat_history = []
    st.session_state.final_report = None
    st.session_state.survey_pages = pages[:page_index] + [restarted_page]
    st.session_state.survey_page_index = page_index
    st.session_state.survey_history_open = False
    st.session_state.survey_open = True
    st.session_state.chat_restart_page_index = None
    st.session_state.chat_restart_return_to_survey = False
    _clear_survey_drafts_from(page_index)


def _clear_survey_drafts() -> None:
    for key in list(st.session_state.keys()):
        if key.startswith(
            ("survey_answer_", "survey_choice_", "survey_other_", "survey_skip_")
        ):
            st.session_state.pop(key, None)


def _close_survey_dialog() -> None:
    if st.session_state.chat_state is None:
        selected = st.session_state.get("survey_work_type_selection")
        if selected is not None:
            st.session_state.survey_work_type_draft = list(selected)
        selected_must_keep = st.session_state.get("survey_must_keep_selection")
        if selected_must_keep is not None:
            st.session_state.survey_must_keep_draft = list(selected_must_keep)
    else:
        _save_survey_page_draft()
    st.session_state.survey_open = False
    st.session_state.survey_history_open = False


def _remember_work_type_selection() -> None:
    st.session_state.survey_work_type_draft = (
        list(st.session_state.survey_work_type_selection)
    )


def _remember_must_keep_selection() -> None:
    st.session_state.survey_must_keep_draft = (
        list(st.session_state.survey_must_keep_selection)
    )


def _navigate_to_previous_survey_page() -> None:
    _save_survey_page_draft()
    st.session_state.survey_page_index -= 1


def _cancel_chat_restart() -> None:
    st.session_state.survey_open = (
        st.session_state.chat_restart_return_to_survey
        and st.session_state.chat_state is not None
    )
    st.session_state.chat_restart_page_index = None
    st.session_state.chat_restart_return_to_survey = False


def _restart_chat_from_beginning() -> None:
    st.session_state.chat_state = None
    st.session_state.chat_history = []
    st.session_state.chat_audit_context = None
    st.session_state.chat_finished = False
    st.session_state.final_report = None
    st.session_state.survey_work_type = []
    st.session_state.survey_work_type_draft = []
    st.session_state.survey_work_type_selection = []
    st.session_state.survey_must_keep = []
    st.session_state.survey_must_keep_draft = []
    st.session_state.survey_must_keep_selection = []
    st.session_state.survey_pages = []
    st.session_state.survey_page_index = 0
    st.session_state.survey_history_open = False
    st.session_state.chat_restart_page_index = None
    st.session_state.chat_restart_return_to_survey = False
    st.session_state.survey_open = True
    _clear_survey_drafts()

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
        elif kind == "start_chat":
            must_keep = list(operation.get("must_keep", []))
            chat = backend.initialize_chat(
                st.session_state.audit_result,
                str(uploaded.file_id),
                operation["work_types"],
                must_keep=must_keep,
            )
            page = backend.generate_chat_question_page(
                chat["state"],
                chat["audit_context"],
            )
            st.session_state.chat_state = page["state"]
            st.session_state.chat_history = []
            st.session_state.chat_audit_context = chat["audit_context"]
            st.session_state.chat_finished = page["finished"]
            st.session_state.final_report = None
            st.session_state.survey_work_type = list(operation["work_types"])
            st.session_state.survey_must_keep = must_keep
            st.session_state.survey_pages = [{
                "round_number": page["state"]["round_number"],
                "state_before": page["state_before"],
                "questions": page["questions"],
                "answers": {},
                "choices": {},
                "other_answers": {},
                "skipped_slots": [],
                "draft_answers": {},
                "draft_choices": {},
                "draft_other_answers": {},
                "draft_skipped_slots": [],
            }] if page["questions"] else []
            st.session_state.survey_page_index = 0
            st.session_state.survey_history_open = False
            st.session_state.survey_open = True
        elif kind == "submit_chat_page":
            page = backend.submit_chat_page(
                st.session_state.chat_state,
                operation["answers"],
                operation["skipped_slots"],
                st.session_state.chat_audit_context,
            )
            pages = list(st.session_state.survey_pages)
            current_page = dict(pages[-1])
            current_page["answers"] = dict(operation["answers"])
            current_page["choices"] = dict(operation["choices"])
            current_page["other_answers"] = dict(operation["other_answers"])
            current_page["skipped_slots"] = list(operation["skipped_slots"])
            pages[-1] = current_page
            if page["questions"]:
                pages.append({
                    "round_number": page["state"]["round_number"],
                    "state_before": page["state_before"],
                    "questions": page["questions"],
                    "answers": {},
                    "choices": {},
                    "other_answers": {},
                    "skipped_slots": [],
                    "draft_answers": {},
                    "draft_choices": {},
                    "draft_other_answers": {},
                    "draft_skipped_slots": [],
                })
            st.session_state.survey_pages = pages
            st.session_state.survey_page_index = len(pages) - 1
            st.session_state.chat_state = page["state"]
            st.session_state.chat_finished = page["finished"]
            if page["finished"]:
                st.session_state.survey_open = False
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
        f"{status}"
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
            "요청을 다시 시도합니다..."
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
    st.session_state.survey_open = False
    st.session_state.survey_work_type = []
    st.session_state.survey_work_type_draft = []
    st.session_state.survey_work_type_selection = []
    st.session_state.survey_must_keep = []
    st.session_state.survey_must_keep_draft = []
    st.session_state.survey_must_keep_selection = []
    st.session_state.survey_pages = []
    st.session_state.survey_page_index = 0
    st.session_state.survey_history_open = False
    st.session_state.chat_restart_page_index = None
    st.session_state.chat_restart_return_to_survey = False
    _clear_survey_drafts()
    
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
            "결제 내역을 분석하는 중입니다..."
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
total_cost_text, total_cost_exact = backend._format_compact_kpi_amount(summary["total_cost"])
wasted_cost_text, wasted_cost_exact = backend._format_compact_kpi_amount(summary["wasted_cost"])

with col1:
    st.metric(
        "총 월간 구독 비용",
        total_cost_text,
        help=(
            "필터링된 결제 내역의 월 환산 구독 비용 합계 (월간 = 결제 금액, 연간 = 결제 금액 ÷ 12)"
            + (f"\n\n{total_cost_exact}" if total_cost_exact else "")
        ),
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
        wasted_cost_text,
        help=(
            "유휴 좌석에 매달 나가는 비용입니다. "
            "결제 건별 유휴 좌석 수 × (월간 구독 비용 ÷ 구매 좌석 수)를 더합니다. "
            "중복 구독과는 별개로 계산되므로, 중복이 0건이어도 유휴 좌석이 있으면 금액이 표시됩니다."
            + (f"\n\n{wasted_cost_exact}" if wasted_cost_exact else "")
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
        else:
            show_all = True
        
        metric_columns = ["월간 구독 비용(원)", "월간 추정 낭비 금액(원)"]
        (
            chart_data_long,
            axis_limit,
            outlier_services,
            service_order,
            outlier_labels,
        ) = backend.prepare_chart_display_data(
            chart_data, metric_columns, show_all=show_all
        )
        if axis_limit is not None:
            st.warning(
                "일부 서비스의 금액이 다른 항목들에 비해 크게 높아 그래프 길이를 일부 줄여서 "
                "표시했습니다. **입력하신 금액이 실제 계약 금액과 일치하는지 확인해 주세요.**"
                f"\n\n- **대상 서비스**: {', '.join(outlier_services)}"
            )
            st.caption(
                "금색 점선 막대 안에는 간략히 줄인 금액이 표시되며, "
                "**막대에 마우스를 올리면 정확한 실제 금액을 확인할 수 있습니다.**",
                help=(
                    "전체 서비스 비용의 중간 50% 분포(IQR)를 기준으로 계산한 일반 상한선(Q3 + 1.5×IQR)의 "
                    "10배를 초과하는 금액을 이상치로 판단합니다. 나머지 서비스들의 금액 비교가 쉬워지도록 "
                    "정상 범위의 최댓값을 기준으로 그래프 길이를 맞췄습니다."
                )
            )

        x_encoding = alt.X("표시 금액:Q", title="금액(원)")
        if axis_limit is not None:
            x_encoding = alt.X(
                "표시 금액:Q",
                title="금액(원)",
                scale=alt.Scale(domain=[0, axis_limit], nice=False),
            )

        chart = (
            alt.Chart(chart_data_long)
            .mark_bar()
            .encode(
                x=x_encoding,
                y=alt.Y(
                    "서비스명:N",
                    sort=service_order,
                    title=None,
                ),
                yOffset=alt.YOffset(
                    "비용 항목:N",
                    sort=metric_columns,
                ),
                color=alt.Color(
                    "비용 항목:N",
                    scale=alt.Scale(domain=metric_columns, range=["blue", "red"]),
                    title=None,
                    legend=alt.Legend(title=None, orient="top", offset=15, padding=0),
                ),
                tooltip=[
                    alt.Tooltip("서비스명:N", title="서비스명"),
                    alt.Tooltip("비용 항목:N", title="비용 항목"),
                    alt.Tooltip("금액:Q", title="금액(원)", format=",.0f"),
                    alt.Tooltip("표시 상태:N", title="데이터 구분"),
                ],
            )
        )
        if axis_limit is not None:
            gap = axis_limit * 0.02
            overflow_borders = (
                alt.Chart(chart_data_long)
                .transform_filter(alt.datum["축 범위 초과"])
                .mark_bar(
                    fillOpacity=0,
                    stroke="#fbbf24",
                    strokeWidth=2.5,
                    strokeDash=[4, 2],
                    clip=False,
                )
                .encode(
                    x=alt.X(
                        "표시 금액:Q",
                        scale=alt.Scale(domain=[0, axis_limit], nice=False),
                    ),
                    y=alt.Y("서비스명:N", sort=service_order, title=None),
                    yOffset=alt.YOffset(
                        "비용 항목:N",
                        sort=metric_columns,
                    ),
                    tooltip=[
                        alt.Tooltip("서비스명:N", title="서비스명"),
                        alt.Tooltip("비용 항목:N", title="비용 항목"),
                        alt.Tooltip("금액:Q", title="금액(원)", format=",.0f"),
                        alt.Tooltip("표시 상태:N", title="데이터 구분"),
                    ],
                )
            )
            overflow_extensions = (
                alt.Chart(chart_data_long)
                .transform_filter(alt.datum["축 범위 초과"])
                .transform_calculate(
                    ext_start=f"datum['표시 금액'] + {gap}",
                    ext_end=f"datum['초과 표시 끝'] + {gap}",
                )
                .mark_bar(
                    stroke="#fbbf24",
                    strokeWidth=2.5,
                    strokeDash=[4, 2],
                    clip=False,
                )
                .encode(
                    x=alt.X(
                        "ext_start:Q",
                        scale=alt.Scale(domain=[0, axis_limit], nice=False),
                    ),
                    x2=alt.X2("ext_end:Q"),
                    y=alt.Y("서비스명:N", sort=service_order, title=None),
                    yOffset=alt.YOffset(
                        "비용 항목:N",
                        sort=metric_columns,
                    ),
                    color=alt.Color(
                        "비용 항목:N",
                        scale=alt.Scale(domain=metric_columns, range=["blue", "red"]),
                        legend=None,
                    ),
                    tooltip=[
                        alt.Tooltip("서비스명:N", title="서비스명"),
                        alt.Tooltip("비용 항목:N", title="비용 항목"),
                        alt.Tooltip("금액:Q", title="금액(원)", format=",.0f"),
                        alt.Tooltip("표시 상태:N", title="데이터 구분"),
                    ],
                )
            )
            overflow_arrow = (
                alt.Chart(chart_data_long)
                .transform_filter(alt.datum["축 범위 초과"])
                .transform_calculate(gap_mid=f"datum['표시 금액'] + {gap/2}")
                .mark_text(
                    text="//",
                    align="center",
                    baseline="middle",
                    color="#fbbf24",
                    fontSize=15,
                    fontWeight="bold",
                    clip=False,
                )
                .encode(
                    x=alt.X(
                        "gap_mid:Q",
                        scale=alt.Scale(domain=[0, axis_limit], nice=False),
                    ),
                    y=alt.Y("서비스명:N", sort=service_order, title=None),
                    yOffset=alt.YOffset(
                        "비용 항목:N",
                        sort=metric_columns,
                    ),
                )
            )
            chart = chart + overflow_borders + overflow_extensions + overflow_arrow
            for service_name, metric_name, amount_label in outlier_labels:
                label_filter = (
                    (alt.datum["서비스명"] == service_name)
                    & (alt.datum["비용 항목"] == metric_name)
                )
                overflow_label = (
                    alt.Chart(chart_data_long)
                    .transform_filter(label_filter)
                    .mark_text(
                        text=amount_label,
                        align="right",
                        baseline="middle",
                        dx=-6,
                        color="white",
                        fontSize=11,
                        clip=False,
                    )
                    .encode(
                        x=alt.X(
                            "표시 금액:Q",
                            scale=alt.Scale(domain=[0, axis_limit], nice=False),
                        ),
                        y=alt.Y("서비스명:N", sort=service_order, title=None),
                        yOffset=alt.YOffset(
                            "비용 항목:N",
                            sort=metric_columns,
                        ),
                        tooltip=[
                            alt.Tooltip("서비스명:N", title="서비스명"),
                            alt.Tooltip("비용 항목:N", title="비용 항목"),
                            alt.Tooltip("금액:Q", title="금액(원)", format=",.0f"),
                            alt.Tooltip("표시 상태:N", title="데이터 구분"),
                        ],
                    )
                )
                chart = chart + overflow_label
        chart = chart.properties(padding={"top": 0.5})
        st.altair_chart(chart, width="stretch")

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
        st.write("주 업무와 필수 유지 도구를 선택한 뒤 핵심 질문(최대 12문항·3페이지)에 답하면 맞춤형 비용 절감 리포트를 생성합니다.")
        st.caption("상세 진단은 필터링과 관계없이 전체 결제 내역을 기반으로 진행됩니다.")
        if backend.llm.USE_MOCK:
            st.info("이 챗봇은 실제 LLM이 아닌 모의(MOCK) LLM을 사용하여 동작합니다.")
        else:
            st.info("🔒 Claude AI 실시간 진단 모드 · 개인정보 자동 마스킹 후 요약 데이터만 전송됩니다.")
        if st.button("진단 시작하기", type="primary"):
            st.session_state.survey_work_type_selection = (
                list(st.session_state.survey_work_type_draft)
            )
            st.session_state.survey_must_keep_selection = (
                list(st.session_state.survey_must_keep_draft)
            )
            st.session_state.survey_open = True
            st.rerun()
    elif st.session_state.chat_finished:
        state = st.session_state.chat_state
        if state.get("end_reason") == "skipped":
            st.success("전체 프로세스를 스킵했습니다.")
        elif state.get("end_reason") == "no_questions":
            st.success("진단에 필요한 답변이 모두 입력되었습니다. 맞춤형 분석 결과를 확인해 주세요.")
        else:
            st.success("모든 질문에 답변하거나 스킵했습니다. 분석 결과를 확인할 수 있습니다.")

        if st.session_state.final_report is None:
            if st.button("분석 결과 보러가기", type="primary", width="stretch"):
                _start_llm_operation(
                    "report",
                    "최종 분석 결과를 생성하는 중입니다...",
                )

        final_report = st.session_state.final_report
        if final_report is not None:
            st.subheader("최종 분석 결과")
            st.markdown(_escape_tilde(final_report["summary"]))

            candidate_sets = final_report["candidate_sets"]
            if not candidate_sets:
                st.info("현재 조건에 맞는 추천 후보가 없습니다.")
            else:
                def _candidate_fit_score(item: dict) -> float:
                    val = item.get("fit_percent")
                    return float(val) if isinstance(val, (int, float)) else -1.0

                top_index = max(
                    range(len(candidate_sets)),
                    key=lambda idx: _candidate_fit_score(candidate_sets[idx]),
                )
                strategy_descriptions = {
                    "seat_cleanup": "현재 사용 중인 도구를 100% 유지하면서 미사용 유휴 좌석(유료 구독 계정)만 정리하는 안전한 절감안입니다.",
                    "dedup_consolidation": "활성 사용자가 많은 주력 도구는 유지하고 저활용 중복 도구 정리와 유휴 좌석(유료 계정) 감축을 함께 적용합니다.",
                    "min_cost": "전사 핵심·필수 유지 도구를 보호하면서 기능 손실 없이 월 구독 비용을 최대한 낮추는 적극적 절감안입니다.",
                }
                for idx, candidate in enumerate(candidate_sets):
                    is_top = idx == top_index
                    with st.container(border=True):
                        title_text = _escape_tilde(candidate.get("title", "추천 후보"))
                        if is_top:
                            st.markdown(f"### 🏆 {title_text}  `최적 추천`")
                        else:
                            st.markdown(f"### {title_text}")

                        strategy_key = str(candidate.get("strategy_key") or "")
                        concept_note = strategy_descriptions.get(strategy_key)
                        if not concept_note:
                            raw_title = str(candidate.get("title", ""))
                            if "좌석" in raw_title:
                                concept_note = strategy_descriptions["seat_cleanup"]
                            elif "중복" in raw_title or "통합" in raw_title or "안정" in raw_title:
                                concept_note = strategy_descriptions["dedup_consolidation"]
                            elif "최소" in raw_title or "실속" in raw_title or "절감" in raw_title:
                                concept_note = strategy_descriptions["min_cost"]
                        if concept_note:
                            st.caption(concept_note)

                        metric_columns = st.columns(3)
                        fit_val = candidate.get("fit_percent")
                        cost_val = candidate.get("monthly_cost_krw")
                        saving_val = candidate.get("monthly_saving_krw")
                        current_cost_val = candidate.get("current_monthly_cost_krw")

                        metric_columns[0].metric(
                            "적합도",
                            f"{fit_val:,}%" if isinstance(fit_val, (int, float)) else "정보 없음",
                        )
                        metric_columns[1].metric(
                            "월 예상 비용",
                            f"{int(round(cost_val)):,}원" if isinstance(cost_val, (int, float)) else "정보 없음",
                        )
                        saving_delta = None
                        if isinstance(saving_val, (int, float)) and saving_val > 0:
                            annual_saving = int(round(saving_val * 12))
                            if isinstance(current_cost_val, (int, float)) and current_cost_val > 0:
                                save_rate = saving_val / current_cost_val * 100
                                saving_delta = f"연 {annual_saving:,}원 절감 (-{save_rate:.1f}%)"
                            else:
                                saving_delta = f"연 {annual_saving:,}원 절감"
                        metric_columns[2].metric(
                            "월 예상 절감액",
                            f"{int(round(saving_val)):,}원" if isinstance(saving_val, (int, float)) else "정보 없음",
                            delta=saving_delta,
                        )

                        removed_tools = candidate.get("removed") or []
                        seat_trims = candidate.get("seat_trims") or []
                        kept_tools = candidate.get("tools") or []
                        portfolio_rows = []
                        for tool_name in removed_tools:
                            portfolio_rows.append({
                                "구분": "🗑️ 해지·통합",
                                "서비스명": str(tool_name),
                                "조치 내용": "중복 기능 정리 (주력 도구로 통합)",
                                "월 절감 효과": "전액 절감",
                            })
                        for trim in seat_trims:
                            if not isinstance(trim, dict):
                                continue
                            svc_name = str(trim.get("service") or trim.get("service_name") or "")
                            from_s = trim.get("from_seats")
                            to_s = trim.get("to_seats")
                            trim_save = trim.get("monthly_saving_krw")
                            action_desc = (
                                f"유휴 좌석 감축 ({from_s}석 → {to_s}석)"
                                if from_s is not None and to_s is not None
                                else "유휴 좌석 감축"
                            )
                            save_desc = (
                                f"-{int(round(trim_save)):,}원/월"
                                if isinstance(trim_save, (int, float))
                                else "-"
                            )
                            portfolio_rows.append({
                                "구분": "✂️ 좌석 감축",
                                "서비스명": svc_name,
                                "조치 내용": action_desc,
                                "월 절감 효과": save_desc,
                            })

                        if portfolio_rows:
                            st.markdown("**📋 포트폴리오 재구성 요약 (Before → After)**")
                            st.dataframe(
                                portfolio_rows,
                                hide_index=True,
                                width="stretch",
                            )
                        if kept_tools:
                            st.caption(
                                f"✅ 유지 도구 ({len(kept_tools)}개): {', '.join(str(t) for t in kept_tools)}"
                            )

                        for key, label in (
                            ("matching_reasons", "적합 이유"),
                            ("tradeoffs", "고려 사항"),
                            ("recommendations", "권장 사항"),
                        ):
                            items = candidate.get(key, [])
                            if items:
                                with st.expander(
                                    f"**{label}**",
                                    expanded=(is_top and key == "recommendations"),
                                ):
                                    for item in items:
                                        st.markdown(f"- {_escape_tilde(item)}")
                        if candidate.get("approval_summary"):
                            st.info(_escape_tilde(candidate["approval_summary"]))

        if st.button("이전 답변 보러 가기"):
            st.session_state.survey_history_open = True
            st.session_state.survey_page_index = 0
            st.session_state.survey_open = True
            st.rerun()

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
        if st.button("진단 기록 초기화"):
            st.session_state.chat_restart_page_index = None
            st.session_state.chat_restart_return_to_survey = False
            st.session_state.confirm_chat_restart = True
    else:
        st.info(
            f"{st.session_state.survey_page_index + 1}단계 질문에 답변 중입니다. "
            "질문을 이어가거나 이전 답변을 확인할 수 있습니다."
        )
        if st.button("설문 이어서 하기", type="primary"):
            st.session_state.survey_open = True
            st.rerun()
        skip_col, reset_col = st.columns(2)
        with skip_col:
            if st.button("전체 프로세스 스킵", width="stretch"):
                st.session_state.confirm_whole_skip_return_to_survey = False
                st.session_state.confirm_whole_skip = True
        with reset_col:
            if st.button("진단 기록 초기화", width="stretch"):
                st.session_state.chat_restart_page_index = None
                st.session_state.chat_restart_return_to_survey = False
                st.session_state.confirm_restart_return_to_survey = False
                st.session_state.confirm_chat_restart = True

@st.dialog(
    "진단 초기화",
    icon="⚠️",
    on_dismiss=_cancel_chat_restart,
)
def confirm_chat_restart() -> None:
    st.markdown("### 분석 기록을 모두 초기화하시겠습니까?")
    st.warning("이전 대화와 모든 답변을 지우고 진단을 처음부터 시작합니다.")
    confirm_col, cancel_col = st.columns([2, 1])
    with confirm_col:
        if st.button("완전히 처음부터 시작", type="primary", width="stretch"):
            _restart_chat_from_beginning()
            st.session_state.confirm_restart_return_to_survey = False
            st.rerun()
    with cancel_col:
        if st.button("취소", width="stretch"):
            _cancel_chat_restart()
            if st.session_state.confirm_restart_return_to_survey:
                st.session_state.survey_open = True
            st.session_state.confirm_restart_return_to_survey = False
            st.rerun()


@st.dialog("전체 프로세스 스킵", icon="⚠️")
def confirm_whole_skip() -> None:
    """전체 프로세스 스킵 최종 확인 팝업창"""
    st.markdown("### 상세 진단을 여기서 중단하시겠습니까?")
    st.warning("현재까지의 답변만으로 진단 결과를 분석합니다. 정보가 충분하지 않아 실제와 다르거나 부정확한 결과가 나올 수 있습니다.")
    confirm_col, cancel_col = st.columns([2, 1])
    with confirm_col:
        if st.button("모두 건너뛰기", type="primary", width="stretch"):
            _save_survey_page_draft()
            pages = list(st.session_state.survey_pages)
            answers = {}
            skipped_slots = []
            current_questions = st.session_state.chat_state.get(
                "current_questions",
                [],
            )
            if pages and current_questions:
                page = dict(pages[-1])
                page_slot_ids = [
                    str(question["slot_id"]) for question in page["questions"]
                ]
                current_slot_ids = [
                    str(question["slot_id"]) for question in current_questions
                ]
                if page_slot_ids == current_slot_ids:
                    skipped_slots = list(page.get("draft_skipped_slots", []))
                    answers = {
                        slot_id: answer
                        for slot_id, answer in page.get("draft_answers", {}).items()
                        if slot_id not in skipped_slots
                    }
                    page["answers"] = answers
                    page["choices"] = {
                        slot_id: choice
                        for slot_id, choice in page.get("draft_choices", {}).items()
                        if slot_id in answers
                    }
                    page["other_answers"] = {
                        slot_id: answer
                        for slot_id, answer in page.get(
                            "draft_other_answers",
                            {},
                        ).items()
                        if slot_id in answers
                    }
                    page["skipped_slots"] = skipped_slots
                    page["draft_answers"] = {}
                    page["draft_choices"] = {}
                    page["draft_other_answers"] = {}
                    page["draft_skipped_slots"] = []
                    pages[-1] = page
                    st.session_state.survey_pages = pages

            result = backend.skip_whole_chat(
                st.session_state.chat_state,
                answers,
                skipped_slots,
            )
            st.session_state.chat_state = result["state"]
            st.session_state.chat_finished = True
            st.session_state.chat_history.append({
                "role": "system",
                "content": "전체 프로세스를 스킵했습니다.",
            })
            st.session_state.confirm_whole_skip_return_to_survey = False
            st.rerun()
    with cancel_col:
        if st.button("취소", width="stretch"):
            if st.session_state.confirm_whole_skip_return_to_survey:
                st.session_state.survey_open = True
            st.session_state.confirm_whole_skip_return_to_survey = False
            st.rerun()


if st.session_state.pop("confirm_chat_restart", False):
    confirm_chat_restart()

if st.session_state.pop("confirm_whole_skip", False):
    confirm_whole_skip()

@st.dialog(
    "AI 맞춤형 상세 진단",
    width="large",
    on_dismiss=_close_survey_dialog,
)
def show_survey_dialog() -> None:
    if st.session_state.survey_history_open:
        pages = st.session_state.survey_pages
        if not pages:
            st.info("저장된 답변이 없습니다.")
            return

        page_index = st.session_state.survey_page_index
        page = pages[page_index]
        round_number = page.get("round_number", page_index + 1)
        st.caption(f"이전 대화 기록 · 질문 페이지 {round_number}")
        st.divider()
        for question_number, question in enumerate(page["questions"], start=1):
            slot_id = str(question["slot_id"])
            st.markdown(f"**{question_number}. {_escape_tilde(question['question'])}**")
            st.write(_escape_tilde(_survey_page_answer_text(page, slot_id)))
            st.divider()

        previous_col, next_col = st.columns(2)
        with previous_col:
            if st.button(
                "이전 페이지",
                width="stretch",
                disabled=page_index == 0,
            ):
                st.session_state.survey_page_index -= 1
                st.rerun()
        with next_col:
            if st.button(
                "다음 페이지",
                width="stretch",
                disabled=page_index >= len(pages) - 1,
            ):
                st.session_state.survey_page_index += 1
                st.rerun()
        return

    if st.session_state.chat_state is None:
        st.info("선택한 주요 업무에 따라 AI 어시스턴트가 분석을 위한 질문을 제시합니다.\n\n질문에 답변하거나 스킵하면서 상세 진단을 진행할 수 있습니다.")
        st.markdown("### 1. 해당하는 주요 업무를 하나 이상 선택해 주세요.")
        st.pills(
            "주 업무 내용을 선택해 주세요.",
            ["개발", "디자인", "문서/PM", "세일즈", "경영지원"],
            selection_mode="multi",
            key="survey_work_type_selection",
            on_change=_remember_work_type_selection,
            label_visibility="collapsed",
        )
        service_options = backend.get_survey_service_options(
            st.session_state.audit_result
        )
        if service_options:
            st.markdown("### 2. 반드시 유지해야 할 도구가 있나요? *(선택)*")
            st.caption("선택한 도구는 비용 최적화 추천안에서 해지·교체 대상에서 제외됩니다.")
            valid_draft = [
                svc
                for svc in st.session_state.get("survey_must_keep_selection", [])
                if svc in service_options
            ]
            if valid_draft != st.session_state.get("survey_must_keep_selection", []):
                st.session_state.survey_must_keep_selection = valid_draft
            st.pills(
                "필수 유지 도구",
                service_options,
                selection_mode="multi",
                key="survey_must_keep_selection",
                on_change=_remember_must_keep_selection,
                label_visibility="collapsed",
            )
        next_col, close_col = st.columns([2, 1])
        with next_col:
            if st.button("다음 단계", type="primary", width="stretch"):
                work_types = list(st.session_state.survey_work_type_selection)
                must_keep = list(st.session_state.get("survey_must_keep_selection", []))
                if not work_types:
                    st.error("주 업무를 하나 이상 선택해 주세요.")
                else:
                    _start_llm_operation(
                        "start_chat",
                        "핵심 질문 묶음을 생성하는 중입니다...",
                        work_types=work_types,
                        must_keep=must_keep,
                    )
        with close_col:
            if st.button("취소", width="stretch"):
                _close_survey_dialog()
                st.rerun()
        return

    if st.session_state.chat_finished:
        st.success("진단 질문이 모두 완료되었습니다.")
        if st.button("결과 화면으로 돌아가기", type="primary", width="stretch"):
            st.session_state.survey_open = False
            st.rerun()
        return

    pages = st.session_state.survey_pages
    page_index = st.session_state.survey_page_index
    page = pages[page_index]
    questions = page["questions"]
    is_previous_page = page_index < len(pages) - 1
    chat_state = st.session_state.chat_state or {}
    total_target = int(
        chat_state.get("total_target_slots")
        or (
            len(chat_state.get("missing_slots", []))
            + len(chat_state.get("answer_history", []))
            + len(chat_state.get("skipped_slots", []))
        )
        or len(questions)
    )
    resolved_count = min(
        total_target,
        len(chat_state.get("answer_history", []))
        + len(chat_state.get("skipped_slots", [])),
    )
    est_total_pages = max(
        page.get("round_number", page_index + 1),
        (total_target + backend.MAX_QUESTIONS_PER_PAGE - 1)
        // backend.MAX_QUESTIONS_PER_PAGE,
    )
    work_label = " / ".join(st.session_state.survey_work_type)
    keep_label = (
        f" · 필수 유지 {len(st.session_state.survey_must_keep)}개"
        if st.session_state.survey_must_keep
        else ""
    )
    st.caption(
        f"{work_label} 업무{keep_label} · "
        f"페이지 {page.get('round_number', page_index + 1)}/{est_total_pages}"
    )
    if total_target > 0:
        st.progress(
            resolved_count / total_target,
            text=f"진행률 {resolved_count}/{total_target}문항 완료",
        )
    st.divider()

    if is_previous_page:
        for question_number, question in enumerate(questions, start=1):
            slot_id = question["slot_id"]
            st.markdown(f"**{question_number}. {_escape_tilde(question['question'])}**")
            st.write(_escape_tilde(_survey_page_answer_text(page, slot_id)))
            st.divider()
    else:
        for question_number, question in enumerate(questions, start=1):
            slot_id = question["slot_id"]
            answer_key = _survey_answer_key(page_index, slot_id)
            skip_key = _survey_skip_key(page_index, slot_id)
            saved_skips = set(page.get("draft_skipped_slots", []))
            if skip_key not in st.session_state and slot_id in saved_skips:
                st.session_state[skip_key] = True
            skipped = st.session_state.get(skip_key, slot_id in saved_skips)
            st.markdown(f"**{question_number}. {_escape_tilde(question['question'])}**")

            raw_options = question.get("options")
            options = (
                [str(option) for option in raw_options]
                if isinstance(raw_options, list)
                else []
            )
            is_multi_select = bool(question.get("multi_select")) or (
                str(slot_id) in backend.get_multi_select_slots()
            )
            if options and is_multi_select:
                st.caption("복수 선택 가능")
                choices = list(options)
                if "기타" not in choices:
                    choices.append("기타")
                choice_key = _survey_choice_key(page_index, slot_id)
                saved_choice = page.get("draft_choices", {}).get(slot_id, [])
                if choice_key not in st.session_state:
                    initial_choices = (
                        [c for c in saved_choice if c in choices]
                        if isinstance(saved_choice, list)
                        else ([saved_choice] if saved_choice in choices else [])
                    )
                    st.session_state[choice_key] = initial_choices
                selected_choices = st.pills(
                    "선택지",
                    choices,
                    selection_mode="multi",
                    key=choice_key,
                    disabled=skipped,
                    label_visibility="collapsed",
                    format_func=_escape_tilde,
                )
                if selected_choices and "기타" in selected_choices:
                    other_key = _survey_other_key(page_index, slot_id)
                    saved_other = page.get("draft_other_answers", {}).get(
                        slot_id,
                        "",
                    )
                    if other_key not in st.session_state and saved_other:
                        st.session_state[other_key] = saved_other
                    st.text_input(
                        "기타 내용",
                        key=other_key,
                        placeholder="직접 입력해 주세요.",
                        disabled=skipped,
                        label_visibility="collapsed",
                    )
            elif options:
                choices = list(options)
                if "기타" not in choices:
                    choices.append("기타")
                choice_key = _survey_choice_key(page_index, slot_id)
                saved_choice = page.get("draft_choices", {}).get(slot_id)
                if choice_key in st.session_state:
                    choice_index = None
                else:
                    choice_index = (
                        choices.index(saved_choice)
                        if saved_choice in choices
                        else None
                    )
                choice = st.radio(
                    "선택지",
                    choices,
                    index=choice_index,
                    key=choice_key,
                    horizontal=True,
                    disabled=skipped,
                    label_visibility="collapsed",
                    format_func=_escape_tilde,
                )
                if choice == "기타":
                    other_key = _survey_other_key(page_index, slot_id)
                    saved_other = page.get("draft_other_answers", {}).get(
                        slot_id,
                        "",
                    )
                    if other_key not in st.session_state and saved_other:
                        st.session_state[other_key] = saved_other
                    st.text_input(
                        "기타 내용",
                        key=other_key,
                        placeholder="직접 입력해 주세요.",
                        disabled=skipped,
                        label_visibility="collapsed",
                    )
            else:
                saved_answer = page.get("draft_answers", {}).get(slot_id)
                if answer_key not in st.session_state and saved_answer is not None:
                    st.session_state[answer_key] = saved_answer
                st.text_area(
                    "답변",
                    key=answer_key,
                    placeholder="답변을 입력하거나 이 질문을 스킵하세요.",
                    disabled=skipped,
                    label_visibility="collapsed",
                )
            st.button(
                "스킵 취소" if skipped else "이 질문 스킵",
                key=f"survey_skip_button_{page_index}_{slot_id}",
                on_click=_toggle_survey_skip,
                args=(page_index, slot_id),
            )
            st.divider()

    previous_col, reset_col, next_col, data_col, skip_col = st.columns(
        [1.1, 1.15, 1.5, 1.1, 1.2]
    )
    with previous_col:
        if page_index > 0:
            st.button(
                "⬅ 이전",
                width="stretch",
                on_click=_navigate_to_previous_survey_page,
            )
    with reset_col:
        with st.popover(
            "여기부터 다시"
            if is_previous_page
            else "페이지 초기화",
            width=480,
        ):
            if is_previous_page:
                round_number = page.get("round_number", page_index + 1)
                st.warning(
                    f"{round_number}단계부터 다시 시작하면 이 페이지와 그 이후에 진행된 "
                    "모든 대화 및 답변이 초기화됩니다. 이전 단계까지 작성한 내용은 안전하게 유지됩니다."
                )
            else:
                st.warning(
                    "현재 페이지부터 다시 시작하면 지금 보고 계신 페이지의 답변만 지워집니다. "
                    "이전 단계의 답변은 안전하게 유지됩니다."
                )
            if st.button(
                "이 페이지부터 다시 시작",
                type="primary",
                width="stretch",
            ):
                _rewind_survey_to_page(page_index)
                st.rerun()
            if st.button("처음부터 다시 시작", width="stretch"):
                _save_survey_page_draft()
                st.session_state.survey_open = False
                st.session_state.confirm_restart_return_to_survey = True
                st.session_state.confirm_chat_restart = True
                st.rerun()
    with next_col:
        if is_previous_page:
            if st.button("다음 페이지 ➔", type="primary", width="stretch"):
                st.session_state.survey_page_index += 1
                st.rerun()
        elif st.button(
            "제출 및 완료 ➔"
            if len(chat_state.get("missing_slots", [])) <= len(questions)
            else "다음 질문 ➔",
            type="primary",
            width="stretch",
        ):
            _save_survey_page_draft()
            draft = st.session_state.survey_pages[page_index]
            skipped_slots = list(draft["draft_skipped_slots"])
            answers = {
                slot_id: answer
                for slot_id, answer in draft["draft_answers"].items()
                if slot_id not in skipped_slots
            }
            unanswered_numbers = [
                question_number
                for question_number, question in enumerate(questions, start=1)
                if str(question["slot_id"]) not in skipped_slots
                and not answers.get(str(question["slot_id"]), "").strip()
            ]
            if unanswered_numbers:
                st.error(
                    f"{unanswered_numbers[0]}번 문항에 응답하거나 스킵해 주세요."
                )
            else:
                _start_llm_operation(
                    "submit_chat_page",
                    "답변을 반영하고 다음 질문 묶음을 생성하는 중입니다...",
                    answers=answers,
                    skipped_slots=skipped_slots,
                    choices=draft["draft_choices"],
                    other_answers=draft["draft_other_answers"],
                )
    with data_col:
        if st.button("대시보드 보기", width="stretch"):
            _save_survey_page_draft()
            st.session_state.survey_open = False
            st.rerun()
    with skip_col:
        if st.button("전체 스킵", width="stretch"):
            _save_survey_page_draft()
            st.session_state.survey_open = False
            st.session_state.confirm_whole_skip_return_to_survey = True
            st.session_state.confirm_whole_skip = True
            st.rerun()


if st.session_state.survey_open:
    show_survey_dialog()