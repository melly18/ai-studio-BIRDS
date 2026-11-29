"""13주차 B2: 최종 리포트 파이프라인·전송 요약 프리뷰·토큰 usage 헬퍼 테스트.

실제 API는 호출하지 않는다(call_llm_request를 mock 응답으로 대체).
"""

from types import SimpleNamespace

import pytest

import backend
import core.llm_utils as llm


AUDIT_CONTEXT = {
    "seat_leakage": [
        {"service_name": "Slack", "wasted_seats": 3, "card_holder_pii": "홍길동"},
    ],
    "duplicate_tags": [
        {"tools": {"Notion", "Confluence"}, "common_tags": {"문서"}},
    ],
}


@pytest.fixture
def captured_prompts(monkeypatch):
    """call_llm_request를 mock으로 바꾸고 전달된 프롬프트를 기록한다."""
    prompts: list[str] = []

    def fake_call(prompt: str) -> str:
        prompts.append(prompt)
        return llm._call_llm_request_mock(prompt)

    monkeypatch.setattr(llm, "call_llm_request", fake_call)
    return prompts


@pytest.mark.parametrize("state", [None, {}])
def test_generate_final_report_without_chat_state(captured_prompts, state):
    """경계: 챗봇을 건너뛰어 state가 비어도 ValueError 없이 리포트를 반환한다."""
    report = backend.generate_final_report(state, AUDIT_CONTEXT)

    assert isinstance(report["summary"], str)
    assert isinstance(report["candidate_sets"], list)
    assert len(captured_prompts) == 1
    assert "PROMPT_PURPOSE=report" in captured_prompts[0]


def test_generate_final_report_includes_chat_answers(captured_prompts):
    """정상: 챗봇에서 채운 슬롯이 report 프롬프트에 포함된다."""
    state = {
        "filled_slots": {
            "C-01": {"value": "50명", "source": "user", "evidence": "50명", "round_number": 1}
        },
        "missing_slots": [],
    }
    backend.generate_final_report(state, AUDIT_CONTEXT)

    assert "C-01" in captured_prompts[0]
    assert "50명" in captured_prompts[0]


def test_summary_preview_strips_pii_and_is_json_safe():
    """보안: 전송 요약에 card_holder_pii가 없고 set은 list로 변환된다."""
    preview = backend.get_llm_summary_preview(AUDIT_CONTEXT)

    assert "card_holder_pii" not in str(preview)
    assert "홍길동" not in str(preview)
    assert preview["seat_leakage"][0]["wasted_seats"] == 3
    assert preview["duplicate_tags"][0]["tools"] == ["Confluence", "Notion"]


def test_summary_preview_matches_sent_extra_data(captured_prompts):
    """정상: 화면 프리뷰 내용과 실제 전송 프롬프트의 데이터가 일치한다."""
    preview = backend.get_llm_summary_preview(AUDIT_CONTEXT)
    backend.generate_final_report(None, AUDIT_CONTEXT)

    assert llm._serialize_json(preview, "extra_data") in captured_prompts[0]


def test_summary_preview_handles_missing_context():
    """경계: audit_context가 None이어도 빈 요약을 반환한다."""
    assert backend.get_llm_summary_preview(None) == {
        "seat_leakage": [],
        "duplicate_tags": [],
    }


def test_token_usage_accumulates(monkeypatch):
    """정상: log_usage 기록이 get_token_usage 합계로 조회된다."""
    monkeypatch.setattr(llm, "USAGE_LOG", [])
    assert backend.get_token_usage()["calls"] == 0

    for in_tok, out_tok in [(100, 20), (300, 50)]:
        llm.log_usage(SimpleNamespace(
            model="claude-haiku-5-5",
            usage=SimpleNamespace(input_tokens=in_tok, output_tokens=out_tok),
            stop_reason="end_turn",
        ))

    usage = backend.get_token_usage()
    assert usage["calls"] == 2
    assert usage["input_tokens"] == 400
    assert usage["output_tokens"] == 70
    assert usage["total_tokens"] == 470
    assert usage["last"]["input_tokens"] == 300
