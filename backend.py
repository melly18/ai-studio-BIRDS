"""BIRDS 11주차 Streamlit UI 전용 백엔드 래퍼(Facade) 모듈.

UI(app.py)와 데이터 가공 로직을 철저히 분리하기 위해,
파일 로딩, 정제/마스킹 파이프라인 실행, 사이드바 필터링, KPI 산출,
차트용 데이터 집계 함수 제공.
"""

from __future__ import annotations

from copy import deepcopy
import inspect
import math
from pathlib import Path
from typing import Any, IO
from xmlrpc import client
import pandas as pd
import time, json, re
import anthropic

import core.data_processing as dp
import core.quant_analysis as qa
import core.llm_utils as llm

# 실행 위치(cwd)와 무관하게 data 폴더의 카탈로그를 사용
ROOT_DIR = Path(__file__).resolve().parent
DATA_DIR = ROOT_DIR / "data"
DEFAULT_CATALOG_PATH = str(DATA_DIR / "saas_catalog_30_sample.json")
DEFAULT_SCHEMA_PATH = str(DATA_DIR / "slot_schema.json")

# 정제 스키마(data_processing.CLEAN_OUTPUT_COLUMNS) 기준 컬럼명
COST_COL = "monthly_cost_krw"
SERVICE_COL = "service_name"

WORK_TYPE_PROCESS_CODES = {
    "개발": "P1",
    "디자인": "P2",
    "문서/PM": "P3",
    "세일즈": "P4",
    "경영지원": "P5",
}
PROCESS_SLOT_COUNTS = {"P1": 10, "P2": 9, "P3": 10, "P4": 11, "P5": 12}
COMMON_SLOT_IDS = [f"C-{index:02d}" for index in range(1, 9)]
CORE_COMMON_SLOT_IDS = ["C-01", "C-03", "C-04", "C-05"]
MAX_QUESTIONS_PER_PAGE = 4
MAX_SURVEY_SLOTS = 12


class LLMResponseError(ValueError):
    """LLM 응답을 한 차례 재요청한 뒤에도 파싱할 수 없을 때 발생한다."""

    def __init__(self, message: str, raw_response: str) -> None:
        super().__init__(message)
        self.raw_response = raw_response


def load_csv_with_encoding(uploaded_file: IO[bytes]) -> tuple[pd.DataFrame, str]:
    """업로드된 CSV 파일 객체를 읽어 (DataFrame, 실제 사용된 인코딩)을 반환.

    UTF-8(BOM 포함)로 먼저 읽고, 실패하면 cp949로 재시도한다.

    Args:
        uploaded_file: st.file_uploader가 반환한 UploadedFile 객체.

    Returns:
        (로드된 원본 pandas DataFrame, "utf-8" 또는 "cp949").

    Raises:
        ValueError: 파일이 비어 있거나 CSV 파싱에 실패한 경우.
    """
    # 10주차 load_billing_csv와 동일하게 모든 값을 문자열로 읽음
    read_kwargs = {"dtype": str, "keep_default_na": False}
    try:
        try:
            return pd.read_csv(uploaded_file, encoding="utf-8", **read_kwargs), "utf-8"
        except UnicodeDecodeError:
            uploaded_file.seek(0)  # 파일 포인터를 처음으로 되돌린 뒤 재시도
            return pd.read_csv(uploaded_file, encoding="cp949", **read_kwargs), "cp949"
    except (
        UnicodeDecodeError,
        pd.errors.EmptyDataError,
        pd.errors.ParserError,
    ) as exc:
        raise ValueError(f"CSV 파일을 읽을 수 없습니다: {exc}") from exc


def load_csv_with_fallback(uploaded_file: IO[bytes]) -> pd.DataFrame:
    """업로드된 CSV 파일 객체를 읽어 DataFrame으로 반환 (cp949 재시도 포함).

    하위 호환용 래퍼. 인코딩 정보가 필요하면 load_csv_with_encoding()을 사용한다.

    Raises:
        ValueError: 파일이 비어 있거나 CSV 파싱에 실패한 경우.
    """
    return load_csv_with_encoding(uploaded_file)[0]


# 업로드 전 안내용 필수 열 설명·예시 (열 목록 자체는 dp.CLEAN_REQUIRED_COLUMNS가 단일 기준)
# 예시 PII는 반드시 가상 값만 사용 (배포 보안 3계명)
_REQUIRED_COLUMN_GUIDE: dict[str, tuple[str, str]] = {
    "tx_id": ("결제 거래 ID", "TX-0001"),
    "billing_date": ("결제일 (YYYY-MM-DD)", "2026-10-01"),
    "service_name": ("SaaS 서비스명", "Slack"),
    "department": ("사용 부서", "마케팅"),
    "billing_cycle": ("결제 주기 (월간/연간)", "월간"),
    "seat_count": ("구매 좌석 수", "10"),
    "active_users": ("실제 활성 사용자 수", "7"),
    "billing_amount_krw": ("결제 금액 (원)", "385000"),
    "card_holder_pii": (
        "카드 소유자 정보 (업로드 후 자동 마스킹)",
        "홍길동 / hong@example.com / 0000-0000-0000-0000",
    ),
}


def get_required_columns_guide() -> pd.DataFrame:
    """업로드 전 화면에 표시할 필수 열 안내 표(열 이름/설명/예시) 반환."""
    rows = [
        {
            "열 이름": col,
            "설명": _REQUIRED_COLUMN_GUIDE.get(col, ("", ""))[0],
            "예시": _REQUIRED_COLUMN_GUIDE.get(col, ("", ""))[1],
        }
        for col in dp.CLEAN_REQUIRED_COLUMNS
    ]
    return pd.DataFrame(rows, columns=["열 이름", "설명", "예시"])


def get_template_csv_bytes() -> bytes:
    """필수 열 헤더 + 가상 예시 1행으로 구성된 템플릿 CSV 바이트 반환.

    Excel에서 한글이 깨지지 않도록 UTF-8 BOM(utf-8-sig)으로 인코딩한다.
    """
    columns = list(dp.CLEAN_REQUIRED_COLUMNS)
    example = {col: _REQUIRED_COLUMN_GUIDE.get(col, ("", ""))[1] for col in columns}
    template_df = pd.DataFrame([example], columns=columns)
    return template_df.to_csv(index=False).encode("utf-8-sig")


def _call_with_supported_args(func: Any, *args: Any) -> Any:
    """모듈 함수의 파라미터 개수에 맞춰 안전하게 호출하는 내부 어댑터."""
    sig = inspect.signature(func)
    param_count = len(sig.parameters)
    return func(*args[:param_count])


def _to_json_safe(value: Any) -> Any:
    """set 등 JSON 직렬화가 불가능한 타입을 재귀적으로 변환."""
    if isinstance(value, set):
        return sorted(str(item) for item in value)
    if isinstance(value, dict):
        return {str(k): _to_json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_to_json_safe(item) for item in value]
    return value


def _build_billing_summary(clean_df: pd.DataFrame) -> dict[str, Any]:
    """LLM 전송용 초압축 비용 요약(총 월 비용, 부서별 총액·서비스 목록)을 만든다.

    부서·서비스명·월 비용 컬럼만 집계하므로 card_holder_pii 등 PII는 포함되지 않는다.

    Args:
        clean_df: 정제·마스킹된 결제 내역 DataFrame.

    Returns:
        {"total_monthly_krw": int, "by_department": {부서: {"total_krw": int,
        "services": [서비스명, ...]}}} 형태의 dict. 필요한 컬럼이 없거나
        데이터가 비어 있으면 빈 dict.
    """
    required_cols = {"department", "service_name", COST_COL}
    if clean_df is None or clean_df.empty or not required_cols.issubset(clean_df.columns):
        return {}

    df = clean_df[["department", "service_name", COST_COL]].dropna(
        subset=["department", "service_name"]
    )
    costs = pd.to_numeric(df[COST_COL], errors="coerce").fillna(0)
    by_department: dict[str, dict[str, Any]] = {}
    for department, group in df.assign(**{COST_COL: costs}).groupby("department"):
        by_department[str(department)] = {
            "total_krw": int(round(group[COST_COL].sum())),
            "services": sorted(group["service_name"].astype(str).unique().tolist()),
        }
    return {
        "total_monthly_krw": int(round(costs.sum())),
        "by_department": by_department,
    }


def run_audit_from_df(
    raw_df: pd.DataFrame,
    catalog_path: str = DEFAULT_CATALOG_PATH,
) -> dict[str, Any]:
    """업로드된 원본 DataFrame을 받아 10주차 백엔드 파이프라인 전체 실행.

    Args:
        raw_df: 업로드된 원본 결제 내역 DataFrame.
        catalog_path: 표준 SaaS 카탈로그 JSON 경로.

    Returns:
        정제된 DataFrame(clean_df), 누수 분석(seat_leakage), 중복 분석(duplicate_tags),
        그리고 질문 생성을 진단 시작 후로 미루기 위한 빈 llm_questions를 담은 딕셔너리.

    Raises:
        ValueError: 입력 데이터가 비어 있거나 필수 컬럼이 누락된 경우.
        KeyError: 스키마 필수 컬럼이 존재하지 않는 경우.
    """
    if raw_df is None or raw_df.empty:
        raise ValueError("업로드된 CSV에 데이터가 없습니다.")

    catalog = dp.load_saas_catalog(catalog_path)

    # 1. PII 마스킹 및 데이터 정제 (표준 스키마 순서 준수)
    masked_raw_df = dp.mask_pii_data(raw_df)
    cleaned_df, clean_warnings = _call_with_supported_args(
        dp.clean_billing_csv, masked_raw_df, catalog
    )
    masked_df = dp.mask_pii_data(cleaned_df)

    if masked_df.empty:
        raise ValueError("정제 조건을 통과한 유효한 결제 내역이 없습니다.")

    # 2. 정량 분석 (유휴 좌석 누수 및 중복 기능 태그 탐지)
    seat_leakage = _call_with_supported_args(
        qa.calculate_seat_leakage, masked_df, catalog
    )
    duplicate_tags = _call_with_supported_args(
        qa.detect_duplicate_tags, masked_df, catalog
    )

    available_services = (
        sorted(masked_df[SERVICE_COL].dropna().astype(str).unique().tolist())
        if SERVICE_COL in masked_df.columns
        else []
    )

    return {
        "clean_df": masked_df,
        "clean_warnings": clean_warnings,
        "row_count": int(len(masked_df)),
        "warning_count": len(clean_warnings),
        "seat_leakage": seat_leakage,
        "duplicate_tags": duplicate_tags,
        "billing_summary": _build_billing_summary(masked_df),
        "available_services": available_services,
        "llm_questions": {
            "round_number": 1,
            "questions": [],
            "can_finish_now": False,
        },
    }


def get_filter_options(clean_df: pd.DataFrame) -> dict[str, list[str]]:
    """사이드바 selectbox에 표시할 필터 옵션 목록 반환."""
    dept_col = "department" if "department" in clean_df.columns else None
    cycle_col = "billing_cycle" if "billing_cycle" in clean_df.columns else None

    departments = (
        ["전체"] + sorted(clean_df[dept_col].dropna().astype(str).unique().tolist())
        if dept_col
        else ["전체"]
    )
    billing_cycles = (
        ["전체"] + sorted(clean_df[cycle_col].dropna().astype(str).unique().tolist())
        if cycle_col
        else ["전체"]
    )

    return {
        "departments": departments,
        "billing_cycles": billing_cycles,
    }


def filter_and_summarize(
    clean_df: pd.DataFrame,
    department: str = "전체",
    billing_cycle: str = "전체",
) -> dict[str, Any]:
    """사이드바 필터 조건에 맞춰 DataFrame을 필터링하고 상단 KPI 지표 계산."""
    view_df = clean_df.copy()

    if department != "전체" and "department" in view_df.columns:
        view_df = view_df[view_df["department"] == department]

    if billing_cycle != "전체" and "billing_cycle" in view_df.columns:
        view_df = view_df[view_df["billing_cycle"] == billing_cycle]

    total_cost = int(view_df[COST_COL].sum()) if not view_df.empty else 0

    wasted_seats = 0
    wasted_cost = 0
    if "seat_count" in view_df.columns and "active_users" in view_df.columns:
        unused = (view_df["seat_count"] - view_df["active_users"]).clip(lower=0)
        wasted_seats = int(unused.sum())
        safe_seats = view_df["seat_count"].replace(0, pd.NA)
        unit_cost = (view_df[COST_COL] / safe_seats).fillna(0)
        wasted_cost = int((unused * unit_cost).sum())

    return {
        "filtered_df": view_df,
        "total_cost": total_cost,
        "wasted_seats": wasted_seats,
        "wasted_cost": wasted_cost,
        "row_count": int(len(view_df)),
    }


def get_chart_data(filtered_df: pd.DataFrame) -> pd.DataFrame:
    """st.bar_chart 시각화를 위해 서비스별 구독 비용과 낭비 금액 집계 DataFrame 반환."""
    if filtered_df.empty:
        return pd.DataFrame(columns=["서비스명", "월간 구독 비용(원)", "월간 추정 낭비 금액(원)"])
    
    calculated_df = filtered_df.assign(
        wasted_spend=(
            filtered_df[COST_COL]
            * (filtered_df["seat_count"] - filtered_df["active_users"])
            / filtered_df["seat_count"]
        ).round().astype(int)
    )

    chart_df = (
        calculated_df.groupby(SERVICE_COL, as_index=False)[[COST_COL, "wasted_spend"]]
        .sum()
        .rename(columns={
            SERVICE_COL: "서비스명", COST_COL: "월간 구독 비용(원)",
            "wasted_spend": "월간 추정 낭비 금액(원)"})
        .sort_values(by=["월간 추정 낭비 금액(원)", "월간 구독 비용(원)"], ascending=False)
    )
    return chart_df


def _format_compact_chart_amount(value: float) -> str:
    for divisor, unit in ((1e12, "조"), (1e8, "억"), (1e4, "만")):
        if abs(value) >= divisor:
            formatted_value = f"{value / divisor:,.1f}".rstrip("0").rstrip(".")
            return f"≈{formatted_value}{unit}원"
    return f"≈{value:,.0f}원"


def _format_compact_kpi_amount(value: int) -> tuple[str, str]:
    """KPI 카드 금액을 표시용 문자열과 툴팁용 원금액 문구로 반환.

    1억 원 미만은 기존처럼 전체 금액을 표시하고, 1억 원 이상은 카드 폭에서
    잘리지 않도록 조·억·만 단위로 축약한 뒤 정확한 금액을 툴팁 문구로 돌려준다.
    """
    if abs(value) < 1e8:
        return f"{value:,}원", ""
    return _format_compact_chart_amount(value), f"정확한 금액: {value:,}원"


def prepare_chart_display_data(
    chart_data: pd.DataFrame,
    metric_columns: list[str],
    show_all: bool = True,
) -> tuple[
    pd.DataFrame,
    float | None,
    list[str],
    list[str],
    list[tuple[str, str, str]],
]:
    """차트 표시용으로 금액을 펼치고 극단값의 표시 상한과 대상을 반환."""
    display_data = chart_data if show_all else chart_data.head(10)
    values = display_data[metric_columns].stack().dropna()
    values = values[values.map(math.isfinite)]
    axis_limit = None
    if len(values) >= 4:
        lower_quartile = values.quantile(0.25, interpolation="lower")
        upper_quartile = values.quantile(0.75, interpolation="lower")
        upper_fence = upper_quartile + 1.5 * (upper_quartile - lower_quartile)
        extreme_threshold = upper_fence * 10
        if upper_fence > 0 and values.max() > extreme_threshold:
            normal_values = values[values <= extreme_threshold]
            axis_limit = (
                float(normal_values.max())
                if not normal_values.empty
                else float(upper_fence)
            )

    chart_data_long = display_data.melt(
        id_vars="서비스명",
        value_vars=metric_columns,
        var_name="비용 항목",
        value_name="금액",
    )
    chart_data_long["표시 금액"] = chart_data_long["금액"]
    chart_data_long["초과 표시 끝"] = chart_data_long["표시 금액"]
    chart_data_long["표시 상태"] = "정상"
    chart_data_long["축 범위 초과"] = False
    outlier_services = []
    outlier_labels = []

    if axis_limit is not None:
        overflow_mask = chart_data_long["금액"] > axis_limit
        chart_data_long["표시 금액"] = chart_data_long["금액"].clip(
            upper=axis_limit
        )
        chart_data_long.loc[overflow_mask, "초과 표시 끝"] = axis_limit * 1.04
        chart_data_long["표시 상태"] = chart_data_long["표시 상태"].where(
            ~overflow_mask, "⚠️ 이상치 의심"
        )
        chart_data_long["축 범위 초과"] = overflow_mask
        outlier_labels = [
            (
                service_name,
                metric_name,
                _format_compact_chart_amount(amount),
            )
            for service_name, metric_name, amount in chart_data_long.loc[
                overflow_mask, ["서비스명", "비용 항목", "금액"]
            ].itertuples(index=False, name=None)
        ]
        outlier_services = display_data.loc[
            display_data[metric_columns].gt(axis_limit).any(axis=1),
            "서비스명",
        ].tolist()

    return (
        chart_data_long,
        axis_limit,
        outlier_services,
        display_data["서비스명"].tolist(),
        outlier_labels,
    )


def get_duplicate_table(
        filtered_df: pd.DataFrame,
        catalog_path: str = DEFAULT_CATALOG_PATH
        ) -> pd.DataFrame:
    """선택된 필터에 대한 중복 의심 태그를 DataFrame으로 반환."""
    catalog = dp.load_saas_catalog(catalog_path)
    duplicate_tags = _call_with_supported_args(
            qa.detect_duplicate_tags, filtered_df, catalog
        )
    if not duplicate_tags:
        return pd.DataFrame(columns=["서비스명1", "서비스명2", "중복 기능"])
    
    formatted_data = []
    for item in duplicate_tags:
        service1, service2 = item["tools"]
        common_tags = item.get("common_tags", [])
        formatted_data.append({
            "서비스명1": service1,
            "서비스명2": service2,
            "중복 기능": ", ".join(common_tags) if common_tags else "없음"
        })
    
    return pd.DataFrame(formatted_data)

def rename_columns_for_display(df: pd.DataFrame) -> pd.DataFrame:
    """DataFrame의 컬럼명을 UI 표시용 한글로 변경."""
    rename_map = {
        "tx_id": "결제 거래 ID",
        "billing_date": "결제일",
        "service_name": "서비스명",
        "department": "부서",
        "billing_cycle": "결제 주기",
        "seat_count": "구매 좌석 수",
        "active_users": "실제 사용자 수",
        "billing_amount_krw": "결제 금액(원)",
        "card_holder_pii": "결제 개인정보(마스킹됨)",
        "monthly_cost_krw": "월간 구독 비용(원)"
    }
    return df.rename(columns=rename_map)

def _cleanup_text(text: str) -> str:
    """코드 제거·치환 후 남은 빈 괄호와 잔여 기호·공백을 정리합니다."""
    text = re.sub(r"([(\[])[ \t]*[,:\-][ \t]*", r"\1", text)  # "(, 항목)" -> "(항목)"
    text = re.sub(r"[ \t]*[,:\-][ \t]*([)\]])", r"\1", text)  # "(항목, )" -> "(항목)"
    text = re.sub(r"([(\[])[ \t]+", r"\1", text)              # "( 항목)" -> "(항목)"
    text = re.sub(r"[ \t]+([)\]])", r"\1", text)              # "(항목 )" -> "(항목)"
    text = re.sub(r"\(\s*\)|\[\s*\]", "", text)               # 빈 괄호 "()", "[]" 제거
    text = re.sub(r"[ \t]+([.,!?])", r"\1", text)             # 문장부호 앞 공백 제거
    text = re.sub(r"[ \t]{2,}", " ", text)                    # 연속 공백 축소 (줄바꿈 유지)
    return text.strip()

CODE_REGEX = re.compile(
    r"(?<![A-Za-z0-9])(C-\d{2}|P\d+-S\d{2}|P\d+-\d{2})(?![A-Za-z0-9])([ \t]*[:\-]?[ \t]*)"
)

def remove_internal_codes(text: str) -> str:
    """LLM 출력에서 내부 코드(P1-S01 등)를 제거합니다."""
    if not text:
        return text
    cleaned = CODE_REGEX.sub("", text)
    return _cleanup_text(cleaned)


def _load_slot_schema_dict(schema_path: str = DEFAULT_SCHEMA_PATH) -> dict[str, Any]:
    """slot_schema.json을 딕셔너리로 읽는다. 파일이 없으면 빈 딕셔너리를 반환한다."""
    try:
        return json.loads(dp.load_static_json(schema_path))
    except (FileNotFoundError, ValueError, TypeError):
        return {}


def get_multi_select_slots(schema_path: str = DEFAULT_SCHEMA_PATH) -> set[str]:
    """복수 선택(multi_select=true)으로 지정된 슬롯 ID 집합을 반환한다."""
    schema = _load_slot_schema_dict(schema_path)
    slots = schema.get("slots", {})
    if not isinstance(slots, dict):
        return set()
    return {
        str(slot_id)
        for slot_id, meta in slots.items()
        if isinstance(meta, dict) and meta.get("multi_select") is True
    }


def _extract_detected_services(audit_result: dict[str, Any] | None) -> list[str]:
    """감사 결과(clean_df / available_services / billing_summary)에서 서비스 목록을 추출한다."""
    if not isinstance(audit_result, dict):
        return []

    available = audit_result.get("available_services")
    if isinstance(available, list) and available:
        return sorted({str(item).strip() for item in available if str(item).strip()})

    clean_df = audit_result.get("clean_df")
    if isinstance(clean_df, pd.DataFrame) and not clean_df.empty and SERVICE_COL in clean_df.columns:
        return sorted(
            {
                str(item).strip()
                for item in clean_df[SERVICE_COL].dropna().tolist()
                if str(item).strip()
            }
        )

    billing_summary = audit_result.get("billing_summary")
    if isinstance(billing_summary, dict):
        by_dept = billing_summary.get("by_department", {})
        if isinstance(by_dept, dict):
            services: set[str] = set()
            for dept_info in by_dept.values():
                if isinstance(dept_info, dict):
                    for svc in dept_info.get("services", []):
                        if isinstance(svc, str) and svc.strip():
                            services.add(svc.strip())
            if services:
                return sorted(services)
    return []


def get_survey_service_options(audit_result: dict[str, Any] | None) -> list[str]:
    """설문 시작 화면의 필수 유지 도구(must_keep) 선택용 서비스 목록을 반환한다."""
    return _extract_detected_services(audit_result)


def _select_survey_slots(
    process_codes: list[str],
    *,
    include_c02: bool,
    schema_path: str = DEFAULT_SCHEMA_PATH,
) -> list[str]:
    """공통 핵심 슬롯과 선택 업무의 required 슬롯을 라운드로빈으로 최대 12개까지 선별한다."""
    selected = (
        ["C-01", "C-02", "C-03", "C-04", "C-05"]
        if include_c02
        else list(CORE_COMMON_SLOT_IDS)
    )
    schema = _load_slot_schema_dict(schema_path)
    slots_meta = schema.get("slots", {}) if isinstance(schema, dict) else {}

    per_process_required: list[list[str]] = []
    for code in process_codes:
        if isinstance(slots_meta, dict) and slots_meta:
            required = [
                str(slot_id)
                for slot_id, meta in slots_meta.items()
                if isinstance(meta, dict)
                and meta.get("scope") == code
                and meta.get("priority") == "required"
            ]
        else:
            count = min(4, PROCESS_SLOT_COUNTS.get(code, 0))
            required = [f"{code}-S{idx:02d}" for idx in range(1, count + 1)]
        per_process_required.append(required)

    idx = 0
    while len(selected) < MAX_SURVEY_SLOTS:
        added_any = False
        for req_list in per_process_required:
            if idx < len(req_list) and len(selected) < MAX_SURVEY_SLOTS:
                slot_id = req_list[idx]
                if slot_id not in selected:
                    selected.append(slot_id)
                added_any = True
        if not added_any:
            break
        idx += 1

    return selected[:MAX_SURVEY_SLOTS]


def build_cost_simulation(
    clean_df: pd.DataFrame | None,
    must_keep: list[str] | None = None,
    catalog_path: str = DEFAULT_CATALOG_PATH,
) -> dict[str, Any]:
    """core.quant_analysis.simulate_cost_optimization()을 안전하게 호출해 비용 시뮬레이션 결과를 반환한다."""
    if (
        clean_df is None
        or not isinstance(clean_df, pd.DataFrame)
        or clean_df.empty
        or not hasattr(qa, "simulate_cost_optimization")
    ):
        return {}
    catalog = dp.load_saas_catalog(catalog_path)
    result = qa.simulate_cost_optimization(clean_df, catalog, must_keep=must_keep)
    return _to_json_safe(result)


def get_ai_reply(
    messages: dict[str, Any],
    audit_context: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """llm_utils를 호출해 현재 상태에 맞는 다음 질문 목록을 반환한다."""
    if not isinstance(messages, dict):
        raise TypeError("messages must be a dict")
    state = messages.get("state")
    if not isinstance(state, dict):
        raise TypeError("messages['state'] must be a dict")

    filled_slots = dict(state.get("filled_slots", {}))
    skipped_slots = list(state.get("skipped_slots", []))
    unavailable_slots = set(filled_slots) | set(skipped_slots)
    missing_slots = [
        slot_id
        for slot_id in state.get("missing_slots", [])
        if slot_id not in unavailable_slots
    ]
    if not missing_slots:
        return []
    missing_slot_set = set(missing_slots)

    prompt_state = dict(state)
    prompt_state["filled_slots"] = filled_slots
    prompt_state["missing_slots"] = missing_slots
    prompt_state["skipped_slots"] = skipped_slots
    prompt = llm.build_prompt_template(
        "question",
        prompt_state,
        audit_context or {},
    )
    batch = _call_and_parse_llm_response(prompt, llm.QuestionBatch)

    multi_select_slots = get_multi_select_slots()
    returned_items = batch.get("questions", [])
    questions: list[dict[str, Any]] = []
    used_slots: set[str] = set()
    for item in returned_items:
        slot_id = str(item.get("slot_id", ""))
        if slot_id not in missing_slot_set or slot_id in used_slots:
            continue
        used_slots.add(slot_id)
        question: dict[str, Any] = {
            "question": remove_internal_codes(str(item["question"])),
            "slot_id": slot_id,
            "category": remove_internal_codes(str(item.get("category", "추가 정보"))),
            "priority": str(item.get("priority", "optional")),
        }
        options = item.get("options")
        if isinstance(options, list):
            question["options"] = [
                remove_internal_codes(str(option)) for option in options
            ]
        if slot_id in multi_select_slots:
            question["multi_select"] = True
        questions.append(question)
    return questions


def initialize_chat(
    audit_result: dict[str, Any],
    session_id: str,
    work_types: list[str],
    must_keep: list[str] | None = None,
) -> dict[str, Any]:
    """선택한 업무 프로세스에 맞는 대화 상태를 만들고 질문 생성은 지연한다.

    CSV에서 서비스 목록이 감지되면 C-02(현재 사용 도구)를 자동 채움하고,
    공통 핵심 4개 + 선택 업무 required 슬롯을 라운드로빈으로 최대 12개까지 선별한다.
    """
    if not work_types:
        raise ValueError("주 업무를 하나 이상 선택해야 합니다.")

    selected_work_types = list(dict.fromkeys(work_types))
    unsupported_types = [
        work_type
        for work_type in selected_work_types
        if work_type not in WORK_TYPE_PROCESS_CODES
    ]
    if unsupported_types:
        raise ValueError(f"지원하지 않는 주 업무입니다: {unsupported_types}")

    normalized_must_keep = list(
        dict.fromkeys(
            name.strip()
            for name in (must_keep or [])
            if isinstance(name, str) and name.strip()
        )
    )
    process_codes = list(dict.fromkeys(
        WORK_TYPE_PROCESS_CODES[work_type]
        for work_type in selected_work_types
    ))

    detected_services = _extract_detected_services(audit_result)
    filled_slots: dict[str, Any] = {}
    if detected_services:
        filled_slots["C-02"] = {
            "value": ", ".join(detected_services),
            "source": "csv",
            "evidence": f"CSV 결제 내역 자동 추출 ({len(detected_services)}개 서비스)",
            "round_number": 0,
        }
    missing_slots = _select_survey_slots(
        process_codes,
        include_c02=not bool(detected_services),
    )

    state: dict[str, Any] = {
        "session_id": session_id,
        "round_number": 1,
        "process_codes": process_codes,
        "selected_work_types": selected_work_types,
        "must_keep": normalized_must_keep,
        "filled_slots": filled_slots,
        "missing_slots": missing_slots,
        "total_target_slots": len(missing_slots),
        "skipped_slots": [],
        "question_history": [],
        "answer_history": [],
        "can_finish_now": False,
        "current_questions": [],
        "end_reason": None,
    }
    raw_audit_context: dict[str, Any] = {
        "seat_leakage": audit_result.get("seat_leakage", []),
        "duplicate_tags": audit_result.get("duplicate_tags", []),
        "billing_summary": audit_result.get("billing_summary", {}),
    }
    simulation = build_cost_simulation(
        audit_result.get("clean_df"),
        must_keep=normalized_must_keep,
    )
    if simulation:
        raw_audit_context["current_monthly_cost_krw"] = simulation.get(
            "current_monthly_cost_krw", 0
        )
        raw_audit_context["candidate_tools"] = simulation.get("candidate_tools", [])
        raw_audit_context["pricing_simulation"] = simulation.get(
            "pricing_simulation", []
        )

    audit_context = _to_json_safe(raw_audit_context)
    return {
        "state": state,
        "questions": [],
        "chat_history": [],
        "audit_context": audit_context,
    }


def generate_chat_question_page(
    state: dict[str, Any],
    audit_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """현재 미응답 슬롯에 대한 질문 묶음을 생성한다."""
    next_state = dict(state)
    if not next_state.get("missing_slots"):
        next_state["current_questions"] = []
        next_state["end_reason"] = "completed"
        return {
            "state": next_state,
            "state_before": deepcopy(next_state),
            "questions": [],
            "finished": True,
        }

    state_before = deepcopy(next_state)
    questions = get_ai_reply(
        {"messages": [], "state": next_state},
        audit_context,
    )[:MAX_QUESTIONS_PER_PAGE]
    if not questions:
        next_state["current_questions"] = []
        next_state["end_reason"] = "no_questions"
        return {
            "state": next_state,
            "state_before": state_before,
            "questions": [],
            "finished": True,
        }

    next_state["current_questions"] = questions
    next_state["end_reason"] = None
    return {
        "state": next_state,
        "state_before": state_before,
        "questions": questions,
        "finished": False,
    }


def rewind_chat_to_page(
    state_before: dict[str, Any],
    questions: list[dict[str, Any]],
) -> dict[str, Any]:
    """이전 페이지 시작 시점의 상태를 복원해 해당 질문 묶음부터 재개한다."""
    restored_state = deepcopy(state_before)
    restored_state["current_questions"] = deepcopy(questions)
    restored_state["end_reason"] = None
    restored_state["user_requested_finish"] = False
    return restored_state


def _record_chat_page_answers(
    state: dict[str, Any],
    answers: dict[str, str],
    skipped_slots: list[str],
    *,
    require_all_answers: bool,
) -> dict[str, Any]:
    questions = list(state.get("current_questions", []))
    question_slot_ids = [str(question["slot_id"]) for question in questions]
    question_slot_set = set(question_slot_ids)
    skipped_set = set(skipped_slots)

    if set(answers) - question_slot_set or skipped_set - question_slot_set:
        raise ValueError("현재 질문에 포함되지 않은 문항이 제출되었습니다.")
    if set(answers) & skipped_set:
        raise ValueError("한 문항을 답변과 스킵으로 동시에 제출할 수 없습니다.")
    for slot_id in question_slot_ids:
        if slot_id in skipped_set:
            continue
        if slot_id not in answers and not require_all_answers:
            continue
        answer = answers.get(slot_id)
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("답변하거나 스킵하지 않은 문항이 있습니다.")

    next_state = dict(state)
    next_state["filled_slots"] = dict(next_state.get("filled_slots", {}))
    next_state["missing_slots"] = list(next_state.get("missing_slots", []))
    next_state["skipped_slots"] = list(next_state.get("skipped_slots", []))
    next_state["answer_history"] = list(next_state.get("answer_history", []))
    next_state["question_history"] = list(next_state.get("question_history", []))
    round_number = int(next_state.get("round_number", 1))

    for question in questions:
        slot_id = str(question["slot_id"])
        next_state["question_history"].append({
            "slot_id": slot_id,
            "question": question["question"],
            "round_number": round_number,
        })
        if slot_id in skipped_set:
            next_state["missing_slots"] = [
                missing_slot
                for missing_slot in next_state["missing_slots"]
                if missing_slot != slot_id
            ]
            if slot_id not in next_state["skipped_slots"]:
                next_state["skipped_slots"].append(slot_id)
            continue

        if slot_id not in answers:
            continue

        cleaned_answer = answers[slot_id].strip()
        next_state["missing_slots"] = [
            missing_slot
            for missing_slot in next_state["missing_slots"]
            if missing_slot != slot_id
        ]
        next_state["filled_slots"][slot_id] = {
            "value": cleaned_answer,
            "source": "user",
            "evidence": cleaned_answer,
            "round_number": round_number,
        }
        next_state["answer_history"].append({
            "slot_id": slot_id,
            "answer": cleaned_answer,
            "round_number": round_number,
        })

    return next_state


def submit_chat_page(
    state: dict[str, Any],
    answers: dict[str, str],
    skipped_slots: list[str],
    audit_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """현재 질문 묶음의 답변/스킵을 검증하고 다음 묶음을 생성한다."""
    next_state = _record_chat_page_answers(
        state,
        answers,
        skipped_slots,
        require_all_answers=True,
    )
    round_number = int(next_state.get("round_number", 1))
    next_state["current_questions"] = []
    if not next_state["missing_slots"]:
        next_state["round_number"] = round_number
        next_state["end_reason"] = "completed"
        return {"state": next_state, "questions": [], "finished": True}

    next_state["round_number"] = round_number + 1
    page_result = generate_chat_question_page(next_state, audit_context)
    return page_result


def submit_chat_answer(
    state: dict[str, Any],
    answer: str,
    question: dict[str, Any],
    audit_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """한 질문의 답변과 상태를 누적 갱신한다."""
    next_state = dict(state)
    next_state["filled_slots"] = dict(next_state.get("filled_slots", {}))
    next_state["missing_slots"] = list(next_state.get("missing_slots", []))
    next_state["answer_history"] = list(next_state.get("answer_history", []))
    next_state["question_history"] = list(next_state.get("question_history", []))
    next_state["current_questions"] = list(next_state.get("current_questions", []))

    slot_id = str(question["slot_id"])
    cleaned_answer = answer.strip()
    round_number = int(next_state.get("round_number", 1))
    next_state["filled_slots"][slot_id] = {
        "value": cleaned_answer,
        "source": "user",
        "evidence": cleaned_answer,
        "round_number": round_number,
    }
    next_state["missing_slots"] = [
        slot for slot in next_state["missing_slots"] if slot != slot_id
    ]
    next_state["answer_history"].append({
        "slot_id": slot_id,
        "answer": cleaned_answer,
        "round_number": round_number,
    })
    next_state["question_history"].append({
        "slot_id": slot_id,
        "question": question["question"],
        "round_number": round_number,
    })
    next_state["current_questions"] = [
        item for item in next_state["current_questions"] if item["slot_id"] != slot_id
    ]
    next_state["round_number"] = round_number
    next_question = next_state["current_questions"][0] if next_state["current_questions"] else None
    if next_question is None:
        next_state["round_number"] = round_number + 1
        refill = get_ai_reply(
            {
                "messages": [{"role": "user", "content": cleaned_answer}],
                "state": next_state,
            },
            audit_context,
        )
        if refill:
            next_state["current_questions"] = refill
            next_question = refill[0]
        else:
            next_state["round_number"] = round_number
            next_state["end_reason"] = "completed"
    return {
        "state": next_state,
        "finished": not next_state["current_questions"],
        "next_question": next_question,
    }


def skip_chat_question(
    state: dict[str, Any],
    question: dict[str, Any],
    audit_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """한 질문을 스킵하고 상태를 누적 갱신한다."""
    next_state = dict(state)
    next_state["skipped_slots"] = list(next_state.get("skipped_slots", []))
    next_state["missing_slots"] = list(next_state.get("missing_slots", []))
    next_state["current_questions"] = list(next_state.get("current_questions", []))
    next_state["question_history"] = list(next_state.get("question_history", []))

    slot_id = str(question["slot_id"])
    if slot_id not in next_state["skipped_slots"]:
        next_state["skipped_slots"].append(slot_id)
    next_state["missing_slots"] = [
        slot for slot in next_state["missing_slots"] if slot != slot_id
    ]
    next_state["current_questions"] = [
        item for item in next_state["current_questions"] if item["slot_id"] != slot_id
    ]
    round_number = int(next_state.get("round_number", 1))
    next_state["question_history"].append({
        "slot_id": slot_id,
        "question": question["question"],
        "round_number": round_number,
    })
    next_state["round_number"] = round_number
    next_question = next_state["current_questions"][0] if next_state["current_questions"] else None
    if next_question is None:
        prompt_state = dict(next_state)
        prompt_state["round_number"] = round_number + 1
        refill = get_ai_reply(
            {
                "messages": [{"role": "system", "content": "사용자가 질문을 스킵했습니다."}],
                "state": prompt_state,
            },
            audit_context,
        )
        if refill:
            next_state["round_number"] = round_number + 1
            next_state["current_questions"] = refill
            next_question = refill[0]
        else:
            next_state["end_reason"] = "completed"
    return {
        "state": next_state,
        "finished": not next_state["current_questions"],
        "next_question": next_question,
    }


def skip_whole_chat(
    state: dict[str, Any],
    answers: dict[str, str] | None = None,
    skipped_slots: list[str] | None = None,
) -> dict[str, Any]:
    """현재 페이지의 입력을 반영한 뒤 전체 챗봇 상호작용을 종료한다."""
    next_state = _record_chat_page_answers(
        state,
        answers or {},
        skipped_slots or [],
        require_all_answers=False,
    )
    next_state["can_finish_now"] = True
    next_state["user_requested_finish"] = True
    next_state["current_questions"] = []
    next_state["end_reason"] = "skipped"
    return {"state": next_state, "finished": True}


# =====================================================================
# [13주차 구현 B2 - 박지우] 최종 리포트 파이프라인 · 전송 요약 프리뷰 · 토큰 usage
# =====================================================================

# LLM 전송 요약에서 제외할 개인정보 키 (보안 체크리스트 9번)
_PII_KEYS: frozenset[str] = frozenset({dp.PII_TARGET_COLUMN})


def _default_report_state() -> dict[str, Any]:
    """챗봇을 거치지 않았을 때 사용할 기본 ConversationState."""
    return {
        "round_number": 1,
        "process_codes": ["P1", "P2", "P3", "P4", "P5"],
        "filled_slots": {},
        # run_audit_from_df의 initial_state와 동일하게 미입력 기업 맥락 슬롯을 명시
        "missing_slots": ["C-01", "C-02", "C-03", "C-04"],
        "skipped_slots": [],
    }


def _strip_pii(value: Any) -> Any:
    """중첩된 dict/list에서 PII 키를 재귀적으로 제거한다."""
    if isinstance(value, dict):
        return {
            key: _strip_pii(item)
            for key, item in value.items()
            if key not in _PII_KEYS
        }
    if isinstance(value, list):
        return [_strip_pii(item) for item in value]
    return value


def get_llm_summary_preview(audit_context: dict[str, Any] | None) -> dict[str, Any]:
    """LLM에 실제로 전송되는 분석 요약(extra_data)을 그대로 반환한다.

    원본 CSV 행은 포함하지 않고 Pandas 집계 결과(유휴 좌석 누수, 중복 기능 태그,
    부서별 비용 요약, 비용 시뮬레이션)만 담으며, card_holder_pii 등 PII 키는 제거한다.
    generate_final_report도 이 함수의 결과를 그대로 전송하므로 화면에 보이는 내용과
    실제 전송 내용이 항상 같다.

    Args:
        audit_context: run_audit_from_df 결과 또는 initialize_chat의 audit_context.

    Returns:
        JSON 직렬화 가능한 요약 dict.
    """
    context = audit_context or {}
    summary: dict[str, Any] = {
        "seat_leakage": context.get("seat_leakage", []),
        "duplicate_tags": context.get("duplicate_tags", []),
        "billing_summary": context.get("billing_summary", {}),
    }
    for sim_key in (
        "current_monthly_cost_krw",
        "candidate_tools",
        "pricing_simulation",
    ):
        if sim_key in context:
            summary[sim_key] = context[sim_key]
    return _strip_pii(_to_json_safe(summary))


def _merge_simulation_into_report(
    report: dict[str, Any],
    extra_data: dict[str, Any],
) -> dict[str, Any]:
    """Python 비용 시뮬레이션 수치·포트폴리오 변경 내역을 최종 리포트 카드에 정확히 결합한다."""
    candidate_tools = extra_data.get("candidate_tools")
    pricing_simulation = extra_data.get("pricing_simulation")
    if not isinstance(candidate_tools, list) or not isinstance(pricing_simulation, list):
        return report
    if not candidate_tools and not pricing_simulation:
        return report

    current_cost = extra_data.get("current_monthly_cost_krw")
    tools_by_id = {
        item.get("set_id"): item
        for item in candidate_tools
        if isinstance(item, dict) and item.get("set_id") is not None
    }
    pricing_by_id = {
        item.get("set_id"): item
        for item in pricing_simulation
        if isinstance(item, dict) and item.get("set_id") is not None
    }

    merged = deepcopy(report)
    candidate_sets = merged.get("candidate_sets")
    if not isinstance(candidate_sets, list):
        return merged

    for idx, candidate in enumerate(candidate_sets):
        if not isinstance(candidate, dict):
            continue
        set_id = candidate.get("set_id")
        tool_info = tools_by_id.get(set_id)
        if tool_info is None and idx < len(candidate_tools):
            tool_info = candidate_tools[idx]
            set_id = tool_info.get("set_id")
        price_info = pricing_by_id.get(set_id)
        if price_info is None and idx < len(pricing_simulation):
            price_info = pricing_simulation[idx]

        if isinstance(price_info, dict):
            if "monthly_cost_krw" in price_info:
                candidate["monthly_cost_krw"] = price_info["monthly_cost_krw"]
            if "monthly_saving_krw" in price_info:
                candidate["monthly_saving_krw"] = price_info["monthly_saving_krw"]
        if isinstance(current_cost, (int, float)):
            candidate["current_monthly_cost_krw"] = int(current_cost)
        if isinstance(tool_info, dict):
            for field in ("tools", "removed", "seat_trims", "strategy_key"):
                if field in tool_info:
                    candidate[field] = deepcopy(tool_info[field])
            if not candidate.get("title") and tool_info.get("title"):
                candidate["title"] = tool_info["title"]

    return merged


def generate_final_report(
    state: dict[str, Any] | None,
    audit_context: dict[str, Any] | None,
) -> dict[str, Any]:
    """purpose="report" 최종 리포트 파이프라인을 실행한다.

    build_prompt_template("report") → call_llm_request → parse_and_validate_json(FinalReport)

    Args:
        state: 챗봇에서 누적된 ConversationState. 챗봇을 건너뛰어 None이거나 비어 있으면
            기본 상태로 폴백한다.
        audit_context: 분석 요약 원천(seat_leakage, duplicate_tags, billing_summary, 시뮬레이션).

    Returns:
        FinalReport 스키마(summary, candidate_sets)를 따르는 dict.

    Raises:
        API·파싱 예외는 잡지 않고 그대로 전달한다(B3 UI에서 예외별 안내·재시도 처리).
    """
    report_state = _default_report_state()
    if state:
        report_state.update(state)

    extra_data = get_llm_summary_preview(audit_context)
    prompt = llm.build_prompt_template("report", report_state, extra_data)
    report = _call_and_parse_llm_response(prompt, llm.FinalReport)
    report["summary"] = remove_internal_codes(report["summary"])
    for candidate in report["candidate_sets"]:
        if not isinstance(candidate, dict):
            continue
        for key in ("title", "approval_summary"):
            value = candidate.get(key)
            if isinstance(value, str):
                candidate[key] = remove_internal_codes(value)
        for key in ("matching_reasons", "tradeoffs", "recommendations"):
            values = candidate.get(key)
            if isinstance(values, list):
                candidate[key] = [
                    remove_internal_codes(value) if isinstance(value, str) else value
                    for value in values
                ]
    return _merge_simulation_into_report(report, extra_data)


def get_token_usage() -> dict[str, Any]:
    """core/llm_utils.py가 누적 기록한 API usage를 조회한다.

    Returns:
        {"calls": 호출 횟수, "input_tokens": 누적 입력, "output_tokens": 누적 출력,
         "total_tokens": 합계, "last": 최근 호출 1건 또는 None}
    """
    records = list(getattr(llm, "USAGE_LOG", []))
    input_tokens = sum(int(r.get("input_tokens", 0)) for r in records)
    output_tokens = sum(int(r.get("output_tokens", 0)) for r in records)
    return {
        "calls": len(records),
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": input_tokens + output_tokens,
        "last": records[-1] if records else None,
    }


def _call_with_retry(prompt: str, max_retries: int = 2) -> str:
    """레이트 리밋·타임아웃에 대해 지수 백오프로 최대 한 번 재시도한다."""
    slot_schema = dp.load_static_json(DEFAULT_SCHEMA_PATH)
    for attempt in range(max_retries):
        try:
            return llm.call_llm_request(prompt, slot_schema)
        except (anthropic.RateLimitError, anthropic.APITimeoutError):
            if attempt == max_retries - 1:
                raise
        wait = 2 ** attempt
        time.sleep(wait)

def _call_and_parse_llm_response(prompt: str, schema: type) -> Any:
    """파싱 실패 시 같은 프롬프트로 한 번 재요청한 뒤 최종 원문을 보존한다."""
    raw_response = _call_with_retry(prompt)
    try:
        return llm.parse_and_validate_json(raw_response, schema)
    except (json.JSONDecodeError, ValueError):
        raw_response = _call_with_retry(prompt)
        try:
            return llm.parse_and_validate_json(raw_response, schema)
        except (json.JSONDecodeError, ValueError) as exc:
            raise LLMResponseError(
                f"LLM 응답을 재요청 후에도 파싱하지 못했습니다: {exc}",
                raw_response,
            ) from exc
