import json
import re
import os
from dotenv import load_dotenv
from datetime import datetime
import anthropic
from typing import (
    Any,
    Literal,
    NotRequired,
    Required,
    TypedDict,
    TypeVar,
    cast,
    get_args,
    get_origin,
    get_type_hints,
    is_typeddict,
)

from core.template import(
    _PURPOSES,
    _COMMON_INSTRUCTIONS,
    _QUESTION_INSTRUCTIONS,
    _CONTEXT_INSTRUCTIONS,
    _REPORT_INSTRUCTIONS,
)

from core.schema import(
    SlotValue,
    QuestionItem,
    QuestionBatch,
    ConversationState,
    CompanyContext,
    FinalReport,
)

DTO = TypeVar("DTO")
_JSON_SCHEMAS = (QuestionBatch, CompanyContext, FinalReport)

PromptPurpose = Literal["question", "context", "report"]

# 프롬프트를 system(지시)과 user(데이터)로 나누는 구분자
USER_DATA_SEPARATOR = "<<<USER_DATA>>>"

# output_config(Structured Outputs)용 리포트 JSON 스키마. core.schema.FinalReport와 키를 맞춘다.
_STR_LIST = {"type": "array", "items": {"type": "string"}}
REPORT_OUTPUT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "candidate_sets": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "set_id": {"type": "integer"},
                    "title": {"type": "string"},
                    "fit_percent": {"type": "integer"},
                    "monthly_cost_krw": {"type": "integer"},
                    "monthly_saving_krw": {"type": "integer"},
                    "matching_reasons": _STR_LIST,
                    "tradeoffs": _STR_LIST,
                    "recommendations": _STR_LIST,
                    "approval_summary": {"type": "string"},
                },
                "required": [
                    "set_id", "title", "fit_percent", "monthly_cost_krw",
                    "monthly_saving_krw", "matching_reasons", "tradeoffs",
                    "recommendations", "approval_summary",
                ],
                "additionalProperties": False,
            },
        },
    },
    "required": ["summary", "candidate_sets"],
    "additionalProperties": False,
}


def _validate_typed_dict_keys(value: Any, schema: Any, path: str) -> None:
    """
    지정된 TypedDict 스키마에 따라 JSON 객체의 키 구조를 재귀적으로 검증한다.
    Args:
        value: 검증할 JSON 객체.
        schema: 허용된 TypedDict 스키마.
        path: 검증할 값의 경로.
    Returns:
        None
    Raises:
        ValueError: 필수 키가 없거나 허용되지 않은 키가 포함된 경우.
        TypeError: 스키마가 허용된 TypedDict 타입이 아니거나 JSON 최상위 값이 객체가
            아닌 경우.
    """
    if is_typeddict(schema):
        if not isinstance(value, dict):
            raise TypeError(f"{path} must be an object")

        required_keys = schema.__required_keys__
        allowed_keys = schema.__annotations__
        missing_keys = required_keys - value.keys()
        extra_keys = value.keys() - allowed_keys.keys()
        if missing_keys:
            raise ValueError(
                f"{path} is missing required keys: {sorted(missing_keys)!r}"
            )
        if extra_keys:
            raise ValueError(
                f"{path} contains unsupported keys: {sorted(extra_keys)!r}"
            )

        annotations = get_type_hints(schema, include_extras=True)
        # 재귀적으로 각 키의 값에 대해 타입 검증 수행
        for key, annotation in annotations.items():
            if key in value:
                _validate_typed_dict_keys(value[key], annotation, f"{path}.{key}")
        return

    origin = get_origin(schema)
    args = get_args(schema)
    if origin in (NotRequired, Required) and args:
        _validate_typed_dict_keys(value, args[0], path)
    elif origin is Literal:
        # 허용된 Literal 값 중 하나인지 확인
        if not any(
            type(value) is type(expected) and value == expected
            for expected in args
        ):
            raise ValueError(
                f"{path} must be one of {args!r}; got {value!r}"
            )
    elif origin is list and args:
        if not isinstance(value, list):
            raise TypeError(f"{path} must be a list")
        # 재귀적으로 list 내의 각 항목에 대해 타입 검증 수행
        for index, item in enumerate(value):
            _validate_typed_dict_keys(item, args[0], f"{path}[{index}]")
    elif origin is dict and len(args) == 2:
        if not isinstance(value, dict):
            raise TypeError(f"{path} must be an object")
        # 재귀적으로 dict 내의 각 항목에 대해 타입 검증 수행
        for key, item in value.items():
            _validate_typed_dict_keys(item, args[1], f"{path}[{key!r}]")
    else:
        if isinstance(schema, type) and schema is not Any:
            if not isinstance(value, schema):
                raise TypeError(f"{path} must be of type {schema.__name__}")

def parse_and_validate_json(raw_response: str, schema: type[DTO]) -> DTO:
    """LLM 응답에서 JSON 객체를 추출하고 지정된 DTO의 키 구조를 검증한다.

    Args:
        raw_response: 일반 JSON 또는 마크다운 코드 펜스로 감싼 JSON 문자열.
        schema: 허용된 출력 DTO 타입인 ``QuestionBatch``, ``CompanyContext``
            또는 ``FinalReport``.

    Returns:
        지정된 DTO 구조를 따르는 파싱된 JSON 객체.

    Raises:
        ValueError: raw_response가 유효한 JSON이 아니거나, 지정된 DTO 스키마에
            맞지 않는 경우.
        TypeError: schema가 허용된 DTO 타입이 아니거나, raw_response가 문자열이
            아닌 경우.
    """
    if not isinstance(raw_response, str):
        raise ValueError("raw_response must be a string")
    if not isinstance(schema, type) or schema not in _JSON_SCHEMAS:
        schema_names = ", ".join([s.__name__ for s in _JSON_SCHEMAS])
        raise TypeError(f"schema must be one of: {schema_names}")

    # JSON 코드 펜스 방어
    match = re.search(
        r"```(?:json)?\s*(.*?)\s*```",
        raw_response,
        re.DOTALL | re.IGNORECASE,
    )
    if match:
        json_text = match.group(1).strip()
    else:
        json_text = raw_response.strip()
    
    try:
        parsed = json.loads(json_text)
    except json.JSONDecodeError as error:
        raise ValueError("raw_response does not contain valid JSON") from error

    if not isinstance(parsed, dict):
        raise TypeError("JSON response must be an object")

    # 파싱된 JSON을 지정된 DTO 스키마에 따라 검증
    _validate_typed_dict_keys(parsed, schema, "response")
    return cast(DTO, parsed)


def _serialize_json(value: Any, name: str) -> str:
    """프롬프트 입력을 JSON으로 직렬화하고 지원하지 않는 값을 명확히 보고한다.

    Args:
        value: JSON으로 변환할 상태 또는 추가 분석 데이터.
        name: 오류 메시지에 표시할 입력 이름.

    Returns:
        들여쓰기와 키 정렬이 적용된 JSON 문자열.

    Raises:
        TypeError: 값에 JSON으로 직렬화할 수 없는 객체가 포함된 경우.
    """
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=None)
    except (TypeError, ValueError) as error:
        raise TypeError(
            f"{name} must contain only JSON-serializable values"
        ) from error


def build_prompt_template(
    purpose: PromptPurpose,
    state: ConversationState,
    extra_data: dict | None = None,
) -> str:
    """목적별 작업 지침과 현재 데이터를 포함한 LLM 프롬프트를 생성한다.

    Args:
        purpose: 생성 목적이다. ``question``, ``context``, ``report`` 중 하나여야
            한다.
        state: 현재 대화에서 정리된 상태다. 원본 대화가 아니라 슬롯, 이력,
            프로세스 등의 구조화된 데이터를 담는다. ``question_history``와
            ``answer_history``는 프롬프트에 포함하지 않는다.
        extra_data: Python에서 미리 계산한 분석 요약 데이터다. ``None``이면
            빈 객체로 처리한다.

    Returns:
        현재 상태와 추가 분석 데이터, 목적별 JSON 출력 형식을 포함한 프롬프트
        문자열.

    Raises:
        ValueError: ``purpose``가 허용된 값이 아니거나, ``context`` 또는
            ``report`` 목적에서 상태와 추가 데이터가 모두 비어 있는 경우.
        TypeError: ``state`` 또는 ``extra_data``의 타입이 올바르지 않거나,
            입력 데이터가 JSON으로 직렬화되지 않는 경우.
    """
    if not isinstance(purpose, str) or purpose not in _PURPOSES:
        raise ValueError(
            f"purpose must be one of 'question', 'context', or 'report'; got {purpose!r}"
        )
    if not isinstance(state, dict):
        raise TypeError("state must be a ConversationState-compatible dict")
    if extra_data is not None and not isinstance(extra_data, dict):
        raise TypeError("extra_data must be a dict or None")
    # question_history와 answer_history를 제외한 상태만 프롬프트에 포함
    prompt_state = {
        key: value
        for key, value in state.items()
        if key not in {"question_history", "answer_history"}
    }
    # context 또는 report 목적에서 상태와 추가 데이터가 모두 비어 있는 경우 오류 발생
    if purpose in {"context", "report"} and not prompt_state and extra_data is None:
        raise ValueError(
            f"purpose={purpose!r} requires state or extra_data"
        )

    serialized_state = _serialize_json(prompt_state, "state")
    serialized_extra_data = _serialize_json(
        {} if extra_data is None else extra_data,
        "extra_data",
    )
    missing_fields = [
        field
        for field in ("process_codes", "filled_slots", "missing_slots")
        if field not in prompt_state
    ]
    state_note = ""
    if purpose == "question" and missing_fields:
        state_note = (
            "\n주의: 현재 상태에 다음 필드가 없어 질문 생성에 사용할 수 없다: "
            f"{', '.join(missing_fields)}. 없는 값은 추측하지 마라.\n"
        )

    instructions = {
        "question": _QUESTION_INSTRUCTIONS,
        "context": _CONTEXT_INSTRUCTIONS,
        "report": _REPORT_INSTRUCTIONS,
    }[purpose]
    # USER_DATA_SEPARATOR 앞은 system(지시), 뒤는 user(데이터)로 전송된다.
    return (
        f"PROMPT_PURPOSE={purpose}\n\n"
        f"{_COMMON_INSTRUCTIONS}\n"
        f"{instructions}\n"
        f"{USER_DATA_SEPARATOR}\n"
        f"{state_note}"
        "<데이터>\n"
        "CURRENT_STATE (정리된 상태 JSON):\n"
        f"{serialized_state}\n\n"
        "CURRENT_EXTRA_DATA (Python 계산 요약 JSON):\n"
        f"{serialized_extra_data}\n"
        "</데이터>"
    )

load_dotenv()


def _get_secret_value(key: str) -> str | None:
    """Streamlit Cloud Secrets에 해당 키가 있으면 반환하고, 로컬/pytest 환경에서는 None을 반환한다."""
    try:
        import streamlit as st

        if key in st.secrets:
            value = st.secrets[key]
            return str(value) if value is not None else None
    except Exception:
        return None
    return None


def _get_config(key: str, default: str) -> str:
    secret_val = _get_secret_value(key)
    if secret_val is not None:
        return secret_val
    return os.getenv(key, default)


USE_MOCK = _get_config("USE_MOCK", "true").lower() == "true" # .env로 전환
LLM_MODEL = _get_config("LLM_MODEL", "claude-haiku-5-5")

def _call_llm_request_mock(prompt: str) -> str:
    """
    모의 LLM 응답을 생성한다. 실제 LLM 호출은 아직 구현되지 않았다.
    Args:
        prompt (str): LLM에 전달할 프롬프트 문자열.
    Returns:
        str: LLM의 모의 응답 문자열.
    """
    if "PROMPT_PURPOSE=question" in prompt:
        return json.dumps(
            {
                "round_number": 1,
                "questions": [
                    {
                        "question": "[MOCK] 현재 이 업무에 몇 명이 함께 참여하나요?",
                        "slot_id": "C-01",
                        "category": "[MOCK] 팀 규모",
                        "priority": "required",      #파싱 함수 로직을 위한 mock 제거
                        "options": ["1~5명", "6~20명", "21~50명", "51명 이상"],
                    },
                    {
                        "question": "[MOCK] 현재 사용 중인 도구는 무엇인가요?",
                        "slot_id": "C-02",
                        "category": "[MOCK] 현재 사용 도구",
                        "priority": "required",
                        "options": ["Slack", "Notion", "Jira", "Google Workspace"],
                    },
                    {
                        "question": "[MOCK] 월 예산 범위는 어느 정도인가요?",
                        "slot_id": "C-03",
                        "category": "[MOCK] 예산 범위",
                        "priority": "required",
                        "options": ["월 10만 원 미만", "월 10~50만 원", "월 50~100만 원", "월 100만 원 이상"],
                    },
                    {
                        "question": "[MOCK] 현재 업무에서 가장 큰 병목은 무엇인가요?",
                        "slot_id": "C-04",
                        "category": "[MOCK] 핵심 병목",
                        "priority": "required",
                        "options": ["반복 수작업", "도구 간 정보 분산", "승인·보고 지연", "커뮤니케이션 누락"],
                    },
                    {
                        "question": "[MOCK] 이 업무와 연동이 필요한 다른 시스템이나 도구가 있나요?",
                        "slot_id": "C-05",
                        "category": "[MOCK] 연동 필요 대상",
                        "priority": "conditional",
                        "options": ["사내 메신저", "회계·ERP 시스템", "고객관리(CRM)", "연동 필요 없음"],
                    },
                    {
                        "question": "[MOCK] 이 업무에서 준수해야 하는 보안 또는 규정 요건이 있나요?",
                        "slot_id": "C-06",
                        "category": "[MOCK] 보안·규정 요건",
                        "priority": "conditional",
                        "options": ["개인정보 보호 요건", "업계 인증(ISMS 등)", "내부 보안 정책만 있음", "특별한 요건 없음"],
                    },
                    {
                        "question": "[MOCK] 이 업무를 수행하는 구성원의 IT 숙련도 수준은 어느 정도인가요?",
                        "slot_id": "C-07",
                        "category": "[MOCK] 구성원 IT 숙련도",
                        "priority": "optional",
                        "options": ["낮음 (기본 도구만 사용)", "보통 (협업 도구에 익숙)", "높음 (자동화·연동 직접 설정)"],
                    },
                    {
                        "question": "[MOCK] 이 업무가 하루/한 달에 대략 몇 건인가요?",
                        "slot_id": "C-08",
                        "category": "[MOCK] 업무 빈도·볼륨",
                        "priority": "optional",
                        # options 없음: UI의 주관식 입력 폴백 확인용
                    }
                ],
                "can_finish_now": False,
            },
            ensure_ascii=False,
        )
    if "PROMPT_PURPOSE=context" in prompt:
        return json.dumps(
            {
                 "process_codes": ["P3"],
                "summary": "[MOCK] 문서와 프로젝트 관리 업무의 현재 상태를 정리했습니다.",
                "filled_slots": {},
                "missing_slots": ["C-01", "C-02", "C-03", "C-04"],
                "workflow_summary": "[MOCK] 문서와 프로젝트 태스크를 함께 관리합니다.",
                "bottleneck_memo": "[MOCK] 병목 정보가 아직 충분하지 않습니다.",
                "culture_notes": "",
                "must_keep": ["[MOCK] Notion"],
            },
            ensure_ascii=False,
        )
    if "PROMPT_PURPOSE=report" in prompt:
        return json.dumps(
            {
                "summary": "[MOCK] 최종 진단 요약",
                "candidate_sets": [
                    {
                        "set_id": 1,
                        "title": "[MOCK] 균형형",
                        "fit_percent": 94,
                        "monthly_cost_krw": 0,
                        "monthly_saving_krw": 0,
                        "matching_reasons": [],
                        "tradeoffs": [],
                        "recommendations": [],
                        "approval_summary": "[MOCK] 대표 결재용 요약",
                    }
                ],
            },
            ensure_ascii=False,
        )

# 호출별 usage 누적 기록 (backend.get_token_usage()에서 조회)
USAGE_LOG: list[dict[str, Any]] = []

def log_usage(response):
    in_tok = response.usage.input_tokens
    out_tok = response.usage.output_tokens
    print(f"TOKEN_LOG,{datetime.now():%Y-%m-%d %H:%M:%S},{response.model},{in_tok},{out_tok},{in_tok + out_tok}")
    USAGE_LOG.append({
        "time": f"{datetime.now():%Y-%m-%d %H:%M:%S}",
        "model": response.model,
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "stop_reason": getattr(response, "stop_reason", None),
    })
    usage = response.usage
    cache_write = getattr(usage, "cache_creation_input_tokens", 0) or 0
    cache_read = getattr(usage, "cache_read_input_tokens", 0) or 0
    print(
        f"input={usage.input_tokens}, "
        f"cache_write={cache_write}, cache_read={cache_read}"
    )

def _split_system_and_user(
    prompt: str, slot_schema: str | None
) -> tuple[list[dict[str, Any]], str]:
    """프롬프트를 system 블록 목록과 user 텍스트로 나눈다.

    USER_DATA_SEPARATOR 앞의 지시문은 system으로, 뒤의 데이터는 user로 보낸다.
    slot_schema는 모든 목적에서 같으므로 system 맨 앞에 두고 캐시한다.
    구분자가 없으면 기존처럼 프롬프트 전체를 user로 보낸다.

    Args:
        prompt: build_prompt_template이 만든 프롬프트 문자열.
        slot_schema: 캐시할 슬롯 스키마 JSON 문자열. 없으면 캐시 블록을 생략한다.

    Returns:
        (system 블록 목록, user 텍스트) 튜플.
    """
    system_blocks: list[dict[str, Any]] = []
    if slot_schema:
        # [블록 1] 캐시할 고정 JSON 데이터 (목적과 무관하게 같도록 맨 앞에 배치)
        system_blocks.append({
            "type": "text",
            "text": f"SLOT_SCHEMA (슬롯 정의 JSON):\n{slot_schema}",
            "cache_control": {"type": "ephemeral"},
        })
    instructions, separator, user_text = prompt.partition(USER_DATA_SEPARATOR)
    if not separator:
        return system_blocks, prompt
    # [블록 2] 목적별 지시문 (cache_control 없음)
    system_blocks.append({"type": "text", "text": instructions.strip()})
    return system_blocks, user_text.strip()


def call_llm_request(
    prompt: str,
    slot_schema: str,
    output_schema: dict[str, Any] | None = None,
) -> str:
    """
    요청된 프롬프트를 LLM에 전달하고 응답을 반환한다. 현재는 모의 응답을 반환하도록 설정되어 있다.
    Args:
        prompt (str): LLM에 전달할 프롬프트 문자열.
        output_schema: JSON 스키마 dict. 주어지면 ``output_config``로 응답 구조를 강제한다.
            ``None``이면 기존처럼 강제 없이 호출한다. Mock 모드에서는 무시된다.
    Returns:
        str: LLM의 응답 문자열.
    Raises:
        AssertionError: prompt가 문자열이 아닌 경우.
        AssertionError: prompt에 '출력 형식:'이 포함되어 있지 않은 경우.
    """
    assert isinstance(prompt, str), f"prompt must be a string, not {type(prompt)}"
    assert "출력 형식:" in prompt, f"prompt must contain '출력 형식:' to indicate expected JSON output"
    if USE_MOCK:
            return _call_llm_request_mock(prompt)
    load_dotenv(override=True) # .env 파일을 환경 변수로 로드
    client_kwargs: dict[str, Any] = {
        "timeout": anthropic.Timeout(60.0, connect=5.0),  # 응답 60초, 연결 5초 (기본 10분 대기 방지)
        "max_retries": 0,  # 재시도는 backend._call_with_retry 한 곳에서만 관리
    }
    secret_api_key = _get_secret_value("ANTHROPIC_API_KEY")
    if secret_api_key:
        client_kwargs["api_key"] = secret_api_key
    client = anthropic.Anthropic(**client_kwargs)
    system_blocks, user_text = _split_system_and_user(prompt, slot_schema)
    response = client.messages.create(
    model=LLM_MODEL,
    max_tokens=10000,
    thinking={"type": "disabled"},
    system=system_blocks or anthropic.NOT_GIVEN,
    messages=[{"role": "user", "content": user_text}],
    output_config=(
        {"format": {"type": "json_schema", "schema": output_schema}}
        if output_schema is not None
        else anthropic.NOT_GIVEN
    ),
    )
    log_usage(response)
    text_parts = [block.text for block in response.content if block.type == "text"]
    response_text = "\n".join(text_parts)
    print(f"LLM response text:\n{response_text}\n")
    return response_text.strip()