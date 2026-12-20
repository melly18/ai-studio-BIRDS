"""LLM 역질문 대화 상태와 페이지 동작 테스트."""

from copy import deepcopy

import pytest

import backend
import core.llm_utils as llm


@pytest.fixture
def use_mock_llm(monkeypatch):
    """모든 질문 생성이 실제 API가 아닌 고정 Mock 응답을 사용하도록 한다."""
    monkeypatch.setattr(llm, "USE_MOCK", True)


@pytest.fixture
def first_page(use_mock_llm):
    """Mock LLM으로 개발 업무의 첫 질문 페이지를 만든다."""
    chat = backend.initialize_chat(
        {
            "seat_leakage": [{"service_name": "Slack", "inactive_seats": 5, "wasted_spend": 55000}],
            "duplicate_tags": [{"tools": ["Figma", "Miro"], "common_tags": ["prototyping", "whiteboarding"]}],
            "billing_summary": {"total_monthly_krw": 120000, "by_department": {"개발": {"total_krw": 120000, "services": ["Slack", "Figma", "Miro", "GitHub", "Jira"]}}},
        },
        "test-session",
        ["개발"],
    )
    return backend.generate_chat_question_page(chat["state"], chat["audit_context"])


def test_initialize_chat_deduplicates_work_types():
    """정상: 업무 유형 중복 제거, C-02 CSV 자동 채움, 최대 12문항 상한 및 must_keep을 반영한다."""
    audit_result = {
        "seat_leakage": [{"service_name": "Slack", "inactive_seats": 5, "wasted_spend": 55000}],
        "duplicate_tags": [{"tools": ["Figma", "Miro"], "common_tags": ["prototyping", "whiteboarding"]}],
        "billing_summary": {"total_monthly_krw": 120000, "by_department": {"개발": {"total_krw": 120000, "services": ["Slack", "Figma", "Miro", "GitHub", "Jira"]}}},
    }

    chat = backend.initialize_chat(
        audit_result,
        "session-1",
        ["개발", "디자인", "개발"],
        must_keep=["Slack", "Slack", "  Notion  "],
    )

    state = chat["state"]
    assert state["process_codes"] == ["P1", "P2"]
    assert state["selected_work_types"] == ["개발", "디자인"]
    assert state["must_keep"] == ["Slack", "Notion"]
    assert "C-02" in state["filled_slots"]
    assert state["filled_slots"]["C-02"]["source"] == "csv"
    assert "C-02" not in state["missing_slots"]
    assert state["missing_slots"][:4] == backend.CORE_COMMON_SLOT_IDS
    assert len(state["missing_slots"]) <= backend.MAX_SURVEY_SLOTS
    assert state["missing_slots"] == [
        "C-01", "C-03", "C-04", "C-05",
        "P1-S01", "P2-S01", "P1-S02", "P2-S02",
        "P1-S03", "P2-S03", "P1-S04", "P2-S04",
    ]
    assert state["current_questions"] == []
    assert chat["questions"] == []
    assert chat["audit_context"]["seat_leakage"][0]["inactive_seats"] == 5
    assert chat["audit_context"]["duplicate_tags"][0]["tools"] == ["Figma", "Miro"]
    assert chat["audit_context"]["billing_summary"]["by_department"]["개발"]["services"] == ["Slack", "Figma", "Miro", "GitHub", "Jira"]


def test_initialize_chat_caps_all_work_types_at_max_slots():
    """경계: 5개 업무를 모두 선택해도 missing_slots는 최대 12개(3페이지)를 넘지 않는다."""
    chat = backend.initialize_chat(
        {
            "billing_summary": {
                "total_monthly_krw": 100000,
                "by_department": {"전사": {"total_krw": 100000, "services": ["Slack"]}},
            }
        },
        "session-all",
        ["개발", "디자인", "문서/PM", "세일즈", "경영지원"],
    )

    state = chat["state"]
    assert len(state["missing_slots"]) == backend.MAX_SURVEY_SLOTS
    assert state["missing_slots"][:4] == backend.CORE_COMMON_SLOT_IDS
    assert set(["P1-S01", "P2-S01", "P3-S01", "P4-S01", "P5-S01"]).issubset(
        state["missing_slots"]
    )


def test_initialize_chat_keeps_c02_when_no_csv_services_exist():
    """경계: 감사 결과에 서비스 목록이 없으면 C-02를 자동 채움하지 않고 질문 목록에 유지한다."""
    chat = backend.initialize_chat({}, "session-empty", ["개발"])
    state = chat["state"]

    assert "C-02" not in state["filled_slots"]
    assert "C-02" in state["missing_slots"]
    assert len(state["missing_slots"]) <= backend.MAX_SURVEY_SLOTS


def test_get_multi_select_slots_includes_key_slots():
    """정상: slot_schema.json에서 복수 선택(multi_select=true) 슬롯을 로드한다."""
    multi_slots = backend.get_multi_select_slots()

    assert "C-04" in multi_slots
    assert "C-05" in multi_slots
    assert "P3-S02" in multi_slots
    assert "C-01" not in multi_slots


@pytest.mark.parametrize("work_types", [[], ["지원하지 않는 업무"]])
def test_initialize_chat_rejects_empty_or_unsupported_work_types(work_types):
    """예외: 선택 업무가 없거나 지원하지 않는 종류라면 ValueError를 발생시킨다."""
    with pytest.raises(ValueError):
        backend.initialize_chat({}, "session-1", work_types)


def test_get_ai_reply_returns_only_missing_mock_questions(use_mock_llm):
    """정상: filled_slots과 skipped_slots에 있는 질문, missing_slots에 없는 질문은 questions에 포함되지 않는다."""
    state = {
        "filled_slots": {"C-01": {"value": "5명"}},
        "missing_slots": ["C-02", "C-04", "P1-S01"],
        "skipped_slots": ["C-03"],
    }

    questions = backend.get_ai_reply({"state": state})

    assert [question["slot_id"] for question in questions] == ["C-02", "C-04"]
    assert questions[0]["options"] == ["Slack", "Notion", "Jira", "Google Workspace"]
    assert questions[1].get("multi_select") is True
    assert state["missing_slots"] == ["C-02", "C-04", "P1-S01"]


def test_get_ai_reply_skips_llm_when_all_slots_are_unavailable(
    use_mock_llm, monkeypatch
):
    """경계: 미응답 슬롯이 없으면 LLM을 호출하지 않고 빈 목록을 반환한다."""
    def unexpected_call(*_args, **_kwargs):
        raise AssertionError("LLM should not be called")

    monkeypatch.setattr(llm, "call_llm_request", unexpected_call)

    assert backend.get_ai_reply({
        "state": {
            "filled_slots": {"C-01": {"value": "5명"}},
            "missing_slots": ["C-01"],
            "skipped_slots": [],
        }
    }) == []


@pytest.mark.parametrize("messages", [None, {}, {"state": None}])
def test_get_ai_reply_rejects_invalid_message_state(messages):
    """예외: 대화 입력이나 state가 dict가 아니면 TypeError를 발생시킨다."""
    with pytest.raises(TypeError):
        backend.get_ai_reply(messages)


def test_generate_chat_question_page_caps_questions_and_does_not_mutate_state(
    first_page,
):
    """정상: 생성 결과는 페이지당 최대 문항 수(4문항)를 지키며 입력 상태는 변경하지 않는다."""
    page = first_page

    assert page["finished"] is False
    assert len(page["questions"]) == backend.MAX_QUESTIONS_PER_PAGE
    assert [item["slot_id"] for item in page["questions"]] == [
        "C-01", "C-03", "C-04", "C-05"
    ]
    assert page["state"]["current_questions"] == page["questions"]
    assert page["state_before"]["current_questions"] == []
    assert page["state"]["missing_slots"] == page["state_before"]["missing_slots"]


def test_generate_chat_question_page_finishes_when_no_slots_remain(use_mock_llm):
    """정상: 남은 슬롯이 없으면 LLM을 호출하지 않고 완료 상태를 반환한다."""
    state = {"missing_slots": [], "current_questions": [{"slot_id": "old"}]}

    page = backend.generate_chat_question_page(state)

    assert page["finished"] is True
    assert page["questions"] == []
    assert page["state"]["current_questions"] == []
    assert page["state"]["end_reason"] == "completed"
    assert state["current_questions"] == [{"slot_id": "old"}]


def test_generate_chat_question_page_finishes_when_mock_has_no_relevant_questions(
    use_mock_llm, monkeypatch
):
    """경계: 남은 슬롯에 맞는 질문이 없으면 no_questions로 종료한다."""
    monkeypatch.setattr(backend, "get_ai_reply", lambda *_args, **_kwargs: [])

    page = backend.generate_chat_question_page({
        "missing_slots": ["P1-S01"],
        "filled_slots": {},
        "skipped_slots": [],
        "current_questions": [],
    })

    assert page["finished"] is True
    assert page["questions"] == []
    assert page["state"]["end_reason"] == "no_questions"


def test_submit_chat_page_records_answers_skips_and_generates_next_page(
    first_page, monkeypatch
):
    """정상: 제출한 답변/스킵을 기록하고 다음 질문 페이지(P1 핵심 문항)를 만든다."""
    import json

    page2_response = json.dumps(
        {
            "round_number": 2,
            "questions": [
                {
                    "question": "어떤 종류의 서비스를 개발하시나요?",
                    "slot_id": "P1-S01",
                    "category": "서비스 유형",
                    "priority": "required",
                    "options": ["웹", "모바일 앱", "백엔드 API"],
                },
                {
                    "question": "주로 쓰는 기술 스택은 무엇인가요?",
                    "slot_id": "P1-S02",
                    "category": "기술 스택",
                    "priority": "required",
                    "options": ["React", "Python", "Spring"],
                },
                {
                    "question": "현재 개발 단계는 어디인가요?",
                    "slot_id": "P1-S03",
                    "category": "개발 단계",
                    "priority": "required",
                    "options": ["MVP", "출시 후 운영", "고도화"],
                },
                {
                    "question": "형상관리는 어떻게 진행하시나요?",
                    "slot_id": "P1-S04",
                    "category": "형상관리·협업 방식",
                    "priority": "required",
                    "options": ["GitHub", "GitLab", "Bitbucket"],
                },
            ],
            "can_finish_now": False,
        },
        ensure_ascii=False,
    )
    monkeypatch.setattr(llm, "call_llm_request", lambda *_a, **_kw: page2_response)

    state_before = deepcopy(first_page["state"])
    questions = first_page["questions"]
    answers = {
        question["slot_id"]: f" 답변-{question['slot_id']} "
        for question in questions[:-1]
    }
    skipped = [questions[-1]["slot_id"]]

    next_page = backend.submit_chat_page(
        first_page["state"], answers, skipped, first_page.get("audit_context")
    )

    next_state = next_page["state"]
    assert next_page["finished"] is False
    assert next_state["round_number"] == 2
    assert next_state["filled_slots"]["C-01"]["value"] == "답변-C-01"
    assert next_state["skipped_slots"] == ["C-05"]
    assert next_state["missing_slots"][:4] == [
        "P1-S01", "P1-S02", "P1-S03", "P1-S04"
    ]
    assert [item["slot_id"] for item in next_page["questions"]] == [
        "P1-S01", "P1-S02", "P1-S03", "P1-S04"
    ]
    assert len(next_state["answer_history"]) == 3
    assert len(next_state["question_history"]) == 4
    assert first_page["state"] == state_before


@pytest.mark.parametrize(
    ("answers", "skipped"),
    [
        ({"unknown-slot": "answer"}, []),
        ({"C-01": "answer"}, ["C-01"]),
        ({"C-01": "   "}, []),
        ({}, []),
    ],
)
def test_submit_chat_page_rejects_invalid_or_incomplete_responses(
    first_page, answers, skipped
):
    """예외: 존재하지 않는 슬롯, 답변/스킵 중복, 빈 답변 또는 미응답 제출을 거부한다."""
    with pytest.raises(ValueError):
        backend.submit_chat_page(first_page["state"], answers, skipped)


def test_submit_chat_page_finishes_when_all_questions_are_resolved():
    """정상: 현재 페이지의 질문이 마지막 남은 슬롯이면 추가 페이지 없이 끝난다."""
    state = {
        "round_number": 3,
        "missing_slots": ["C-01", "C-02"],
        "filled_slots": {},
        "skipped_slots": [],
        "current_questions": [
            {"slot_id": "C-01", "question": "첫 질문"},
            {"slot_id": "C-02", "question": "둘째 질문"},
        ],
        "answer_history": [],
        "question_history": [],
    }

    result = backend.submit_chat_page(state, {"C-01": "응답"}, ["C-02"])

    assert result["finished"] is True
    assert result["questions"] == []
    assert result["state"]["round_number"] == 3
    assert result["state"]["end_reason"] == "completed"
    assert result["state"]["missing_slots"] == []


def test_submit_chat_answer_records_trimmed_answer_and_keeps_remaining_questions(
    first_page,
):
    """정상: 한 질문의 응답을 정리해 기록하고 같은 페이지의 다음 질문을 가리킨다."""
    state_before = deepcopy(first_page["state"])
    question = first_page["questions"][0]

    result = backend.submit_chat_answer(
        first_page["state"], "  6~20명  ", question
    )

    assert result["finished"] is False
    assert result["next_question"] == first_page["questions"][1]
    assert result["state"]["filled_slots"]["C-01"]["value"] == "6~20명"
    assert result["state"]["answer_history"] == [{
        "slot_id": "C-01",
        "answer": "6~20명",
        "round_number": 1,
    }]
    assert result["state"]["missing_slots"] == state_before["missing_slots"][1:]
    assert first_page["state"] == state_before


def test_submit_chat_answer_finishes_when_no_questions_remain(use_mock_llm):
    """정상: 마지막 질문에 답하고 남은 슬롯이 없으면 대화를 완료 처리한다."""
    state = {
        "round_number": 2,
        "filled_slots": {},
        "missing_slots": ["C-01"],
        "answer_history": [],
        "question_history": [],
        "current_questions": [{"slot_id": "C-01", "question": "팀 규모는?"}],
    }

    result = backend.submit_chat_answer(
        state,
        "  10명 ",
        state["current_questions"][0],
    )

    assert result["finished"] is True
    assert result["next_question"] is None
    assert result["state"]["round_number"] == 2
    assert result["state"]["end_reason"] == "completed"
    assert result["state"]["missing_slots"] == []


def test_skip_chat_question_keeps_other_questions_in_current_page(first_page):
    """정상: 질문 하나만 스킵하면 나머지 질문을 유지하고 다음 질문을 반환한다."""
    question = first_page["questions"][0]
    state_before = deepcopy(first_page["state"])

    result = backend.skip_chat_question(first_page["state"], question)

    assert result["finished"] is False
    assert result["next_question"] == first_page["questions"][1]
    assert result["state"]["skipped_slots"] == ["C-01"]
    assert result["state"]["missing_slots"] == state_before["missing_slots"][1:]
    assert result["state"]["question_history"] == [{
        "slot_id": "C-01",
        "question": question["question"],
        "round_number": 1,
    }]
    assert first_page["state"] == state_before


def test_skip_chat_question_refills_after_last_page_question(use_mock_llm):
    """경계: 페이지의 마지막 질문을 스킵하면 남은 Mock 질문으로 다음 페이지를 채운다."""
    state = {
        "round_number": 1,
        "filled_slots": {},
        "missing_slots": ["C-01", "C-02"],
        "skipped_slots": [],
        "question_history": [],
        "current_questions": [{"slot_id": "C-01", "question": "팀 규모는?"}],
    }

    result = backend.skip_chat_question(state, state["current_questions"][0])

    assert result["finished"] is False
    assert result["state"]["round_number"] == 2
    assert result["state"]["skipped_slots"] == ["C-01"]
    assert [item["slot_id"] for item in result["state"]["current_questions"]] == ["C-02"]


def test_rewind_chat_to_page_restores_snapshot_without_mutating_inputs(first_page):
    """정상: 페이지의 시작 상태와 질문을 복원하며 기존 입력 상황을 변경하지 않는다."""
    state_before = deepcopy(first_page["state_before"])
    questions_before = deepcopy(first_page["questions"])

    restored = backend.rewind_chat_to_page(
        first_page["state_before"], first_page["questions"]
    )

    assert restored["current_questions"] == questions_before
    assert restored["end_reason"] is None
    assert restored["user_requested_finish"] is False
    assert first_page["state_before"] == state_before
    assert first_page["questions"] == questions_before


def test_skip_whole_chat_records_partial_answers_and_finishes(first_page):
    """정상: 일부 답변만 반영해도 전체 스킵으로 종료할 수 있다."""
    question = first_page["questions"][0]

    result = backend.skip_whole_chat(
        first_page["state"],
        {question["slot_id"]: "  6~20명 "},
    )

    assert result["finished"] is True
    assert result["state"]["filled_slots"]["C-01"]["value"] == "6~20명"
    assert result["state"]["can_finish_now"] is True
    assert result["state"]["user_requested_finish"] is True
    assert result["state"]["current_questions"] == []
    assert result["state"]["end_reason"] == "skipped"
    assert result["state"]["missing_slots"]


def test_skip_whole_chat_rejects_slots_outside_current_page(first_page):
    """예외: 현재 페이지에 없는 슬롯을 전체 스킵 제출에 포함하면 거부한다."""
    with pytest.raises(ValueError):
        backend.skip_whole_chat(
            first_page["state"],
            {"not-a-question": "answer"},
        )
