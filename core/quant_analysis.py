from functools import lru_cache
from itertools import combinations
from typing import Any, TypedDict

import pandas as pd


class SeatLeakage(TypedDict):
    """서비스의 유휴 좌석 수와 추정 월간 낭비 금액."""

    service_name: str  #툴 이름
    inactive_seats: int  #유휴 좌석 수
    wasted_spend: int   #낭비 금액


class DuplicatePair(TypedDict):
    """공통 카테고리 태그를 가진 두 SaaS와 공통 태그 집합."""

    tools: set[str]
    common_tags: set[str]


def calculate_seat_leakage(clean_df: pd.DataFrame) -> list[SeatLeakage]:
    """서비스별 유휴 좌석 수와 월간 낭비 금액을 계산한다.

    각 행은 하나의 결제 기록으로 처리한다. 동일한 서비스에 여러 결제 기록이
    있으면 유휴 좌석 수와 낭비 금액을 모든 기록에 대해 합산한다.

    Args:
        clean_df: 필수 컬럼을 포함하는 정제된 결제 기록 데이터프레임.

    Returns:
        ``clean_df``에 서비스가 처음 나타나는 순서의 ``SeatLeakage`` 리스트.

    Raises:
        TypeError: 입력이 pandas DataFrame이 아닌 경우.
        KeyError: 필수 컬럼이 누락된 경우.
        ValueError: 결측치 또는 유효하지 않은 값이 포함된 경우.
    """
    if not isinstance(clean_df, pd.DataFrame):    #입력이 df가 아닐 때 에러 발생
        raise TypeError("Input must be a pandas DataFrame")
    
    required_columns = {   #꼭 필요한 컬럼들
        "service_name",
        "seat_count",
        "active_users",
        "monthly_cost_krw",
    }
    missing_columns = required_columns.difference(clean_df.columns)   #필요 컬럼이 모두 있는지 확인
    if missing_columns:
        raise KeyError(f"Missing required columns: {sorted(missing_columns)}")

    if clean_df.empty:   #빈 df라면 빈 리스트 반환
        return []

    if clean_df[list(required_columns)].isna().any().any():   #필요 컬럼들의 결측치 확인
        raise ValueError("Input data must not contain missing values")

    numeric_columns = ["seat_count", "active_users", "monthly_cost_krw"]  #이상치 확인 필요한 숫자형 컬럼들
    if (clean_df[numeric_columns] < 0).any().any():   #음수 포함시 에러 발생
        raise ValueError("Seat counts, active users, and costs must not be negative")

    if (clean_df["seat_count"] == 0).any():   #seat_count가 0인 경우 에러 발생(0으로는 나눌 수 없음)
        raise ValueError("seat_count must be greater than zero")

    if (clean_df["active_users"] > clean_df["seat_count"]).any():   #active_users가 seat_count보다 큰 경우 에러 발생(유휴 좌석 음수)
        raise ValueError("active_users cannot exceed seat_count")

    calculated_df = clean_df.assign(   #유휴 좌석 컬럼 생성
        inactive_seats=clean_df["seat_count"] - clean_df["active_users"]
    )
    calculated_df = calculated_df.assign(   #낭비 금액 컬럼 생성(좌석당 단가 * 유휴 좌석 수)
        wasted_spend=(
            calculated_df["monthly_cost_krw"]
            * calculated_df["inactive_seats"]
            / calculated_df["seat_count"]
        ).round().astype(int)
    )

    leakage_report = (
        calculated_df.groupby("service_name", sort=False)[
            ["inactive_seats", "wasted_spend"]
        ]
        .sum()
        .reset_index()
    )

    return leakage_report.to_dict("records")


def _extract_string_list(raw_value: object) -> list[str]:
    """문자열 또는 시퀀스에서 유효한 문자열 목록을 중복 없이 추출한다."""
    if isinstance(raw_value, str):
        raw_value = [raw_value]
    if not isinstance(raw_value, (list, tuple, set)):
        return []
    return list(
        dict.fromkeys(
            item for item in raw_value if isinstance(item, str) and item.strip()
        )
    )


def detect_duplicate_tags(clean_df: pd.DataFrame, catalog: dict) -> list[DuplicatePair]:
    """사용 중인 SaaS 중 공통 카테고리 태그를 가진 쌍을 찾는다.

    ``clean_df``에서는 ``service_name``만 사용하며, 서비스명 또는 카탈로그의
    별칭으로 카탈로그 항목을 식별한다. 결과의 서비스명은 카탈로그의
    ``service_name``이다.

    Args:
        clean_df: ``service_name`` 컬럼을 포함하는 정제된 결제 데이터프레임.
        catalog: ``tools`` 키에 SaaS 카탈로그 목록을 담은 딕셔너리.

    Returns:
        ``{"tools": {서비스명1, 서비스명2}, "common_tags": {공통태그...}}`` 형식의
        ``DuplicatePair`` 리스트.
        공통 태그가 없거나 입력 데이터 또는 카탈로그가 비어 있으면 빈 목록을
        반환한다.

    Raises:
        TypeError: ``clean_df``가 pandas DataFrame이 아닌 경우.
        KeyError: 비어 있지 않은 ``clean_df``에 ``service_name``이 없는 경우.
    """
    if not isinstance(clean_df, pd.DataFrame):
        raise TypeError("Input must be a pandas DataFrame")

    if clean_df.empty or not catalog or not catalog.get("tools"):
        return []

    if "service_name" not in clean_df.columns:
        raise KeyError("Missing required column: service_name")

    catalog_tools = catalog["tools"]
    used_names = {
        value.strip().casefold()
        for value in clean_df["service_name"]
        if isinstance(value, str) and value.strip()
    }

    matched_catalog: list[tuple[str, set[str]]] = []
    seen_service_names: set[str] = set()
    for item in catalog_tools:
        if not isinstance(item, dict):
            continue

        service_name = item.get("service_name")
        if not isinstance(service_name, str) or not service_name.strip():
            continue

        canonical_name = service_name.strip()
        canonical_key = canonical_name.casefold()
        if canonical_key in seen_service_names:
            continue

        aliases = _extract_string_list(item.get("aliases", []))
        names = {canonical_key, *(alias.strip().casefold() for alias in aliases)}
        if used_names.isdisjoint(names):
            continue

        normalized_tags = set(_extract_string_list(item.get("category_tags", [])))
        matched_catalog.append((canonical_name, normalized_tags))
        seen_service_names.add(canonical_key)

    duplicate_pairs: list[DuplicatePair] = []
    for (first_name, first_tags), (second_name, second_tags) in combinations(
        matched_catalog, 2
    ):
        common_tags = first_tags & second_tags
        if common_tags:
            duplicate_pairs.append(
                {"tools": {first_name, second_name}, "common_tags": common_tags}
            )

    return duplicate_pairs


def simulate_cost_optimization(
    clean_df: pd.DataFrame,
    catalog: dict[str, Any],
    must_keep: list[str] | None = None,
) -> dict[str, Any]:
    """좌석 정리·중복 통합·최소 금액 3개 전략의 후보 도구, 좌석 감축 및 월 절감액을 계산한다.

    세 전략 모두 유지되는 도구의 유휴 좌석 감축을 기본 적용한다.
    - seat_cleanup (좌석 정리형): 도구 100% 유지 + 유휴 좌석 감축
    - dedup_consolidation (중복 통합형): 활성 사용자 우선 주력 도구 유지 + 중복 정리 + 유휴 좌석 감축
    - min_cost (최소 금액형): must_keep 및 전사 핵심 도구(활성 60% 이상) 보호 + 최저 비용 조합 + 유휴 좌석 감축

    Args:
        clean_df: 서비스명, 좌석 수, 활성 사용자 수, 월 비용을 포함한 결제 데이터프레임.
        catalog: ``tools`` 키에 서비스 카탈로그 목록을 담은 딕셔너리.
        must_keep: 최적화 조합에서 반드시 유지할 SaaS 이름 목록.

    Returns:
        현재 월 비용, 세 전략별 후보 도구·좌석 정리 내역·적합도 및 비용을 담은 딕셔너리.

    Raises:
        TypeError: ``clean_df``가 DataFrame이 아니거나, 서비스명이 문자열이
            아니거나, 카탈로그의 ``tools``가 리스트가 아닌 경우.
        KeyError: 비어 있지 않은 ``clean_df``에 필요한 컬럼이 없는 경우.
        ValueError: 카탈로그 도구로 기존 기능 태그를 모두 커버할 수 없는 경우.
    """
    if not isinstance(clean_df, pd.DataFrame):
        raise TypeError("Input must be a pandas DataFrame")
    if not isinstance(catalog, dict):
        raise TypeError("catalog must be a dictionary")

    if clean_df.empty:
        return {
            "current_monthly_cost_krw": 0,
            "candidate_tools": [],
            "pricing_simulation": [],
        }

    required_columns = {
        "service_name",
        "seat_count",
        "monthly_cost_krw",
        "active_users",
    }
    missing_columns = required_columns.difference(clean_df.columns)
    if missing_columns:
        raise KeyError(f"Missing required columns: {sorted(missing_columns)}")

    catalog_tools = catalog.get("tools", [])
    if not isinstance(catalog_tools, list):
        raise TypeError("catalog['tools'] must be a list")

    catalog_entries: list[tuple[str, set[str], set[str]]] = []
    catalog_name_to_index: dict[str, int] = {}
    seen_catalog_names: set[str] = set()
    for item in catalog_tools:
        if not isinstance(item, dict):
            continue

        service_name = item.get("service_name")
        if not isinstance(service_name, str) or not service_name.strip():
            continue

        canonical_name = service_name.strip()
        canonical_key = canonical_name.casefold()
        if canonical_key in seen_catalog_names:
            continue

        names = {
            canonical_key,
            *(
                alias.strip().casefold()
                for alias in _extract_string_list(item.get("aliases", []))
            ),
        }
        tags = set(_extract_string_list(item.get("category_tags", [])))
        catalog_index = len(catalog_entries)
        catalog_entries.append((canonical_name, names, tags))
        for name in names:
            catalog_name_to_index.setdefault(name, catalog_index)
        seen_catalog_names.add(canonical_key)

    must_keep_keys = {
        name.strip().casefold()
        for name in (must_keep or [])
        if isinstance(name, str) and name.strip()
    }
    must_keep_indexes = {
        index
        for index, (_, names, _) in enumerate(catalog_entries)
        if not names.isdisjoint(must_keep_keys)
    }

    current_cost = 0
    tool_order: list[str] = []
    tool_display_names: dict[str, str] = {}
    tool_costs: dict[str, int] = {}
    tool_seat_counts: dict[str, int] = {}
    tool_active_users: dict[str, int] = {}
    identity_to_catalog_index: dict[str, int] = {}
    catalog_costs: dict[int, int] = {}
    catalog_active_users: dict[int, int] = {}
    catalog_order: list[int] = []
    unknown_keys: set[str] = set()

    for service_name, seat_count, monthly_cost, active_users in zip(
        clean_df["service_name"],
        clean_df["seat_count"],
        clean_df["monthly_cost_krw"],
        clean_df["active_users"],
    ):
        if not isinstance(service_name, str):
            raise TypeError("service_name values must be strings")

        seat_count = int(seat_count)
        monthly_cost = int(monthly_cost)
        active_users = int(active_users)
        current_cost += monthly_cost
        normalized_name = service_name.strip().casefold()
        catalog_index = catalog_name_to_index.get(normalized_name)
        if catalog_index is not None:
            identity = f"catalog:{catalog_index}"
            if catalog_index not in catalog_costs:
                catalog_order.append(catalog_index)
                tool_order.append(identity)
                tool_display_names[identity] = catalog_entries[catalog_index][0]
                identity_to_catalog_index[identity] = catalog_index
                catalog_costs[catalog_index] = 0
                catalog_active_users[catalog_index] = 0
                tool_costs[identity] = 0
                tool_seat_counts[identity] = 0
                tool_active_users[identity] = 0
            catalog_costs[catalog_index] += monthly_cost
            catalog_active_users[catalog_index] += active_users
            tool_costs[identity] += monthly_cost
            tool_seat_counts[identity] += seat_count
            tool_active_users[identity] += active_users
        else:
            identity = f"unknown:{normalized_name}"
            if identity not in unknown_keys:
                unknown_keys.add(identity)
                tool_order.append(identity)
                tool_display_names[identity] = service_name
                tool_costs[identity] = 0
                tool_seat_counts[identity] = 0
                tool_active_users[identity] = 0
            tool_costs[identity] += monthly_cost
            tool_seat_counts[identity] += seat_count
            tool_active_users[identity] += active_users

    # 서비스별 유휴 좌석 감축 내역을 먼저 계산해 3개 전략의 유지 도구에 공통 적용한다.
    seat_trim_by_identity: dict[str, dict[str, Any]] = {}
    seat_saving_by_identity: dict[str, int] = {}
    for identity in tool_order:
        seat_count = tool_seat_counts[identity]
        active_users = tool_active_users[identity]
        if seat_count <= 0 or active_users >= seat_count:
            continue
        trimmed_seats = seat_count - active_users
        monthly_saving = int(round(
            tool_costs[identity] * trimmed_seats / seat_count
        ))
        seat_saving_by_identity[identity] = monthly_saving
        seat_trim_by_identity[identity] = {
            "service": tool_display_names[identity],
            "from_seats": seat_count,
            "to_seats": active_users,
            "monthly_saving_krw": monthly_saving,
        }

    catalog_trimmed_costs: dict[int, int] = {
        index: catalog_costs[index] - seat_saving_by_identity.get(f"catalog:{index}", 0)
        for index in catalog_order
    }

    tag_order = list(
        dict.fromkeys(
            tag
            for index in catalog_order
            for tag in catalog_entries[index][2]
        )
    )
    tag_indexes = {tag: index for index, tag in enumerate(tag_order)}
    catalog_tag_masks: dict[int, int] = {}
    target_tag_mask = 0
    for index in catalog_order:
        mask = 0
        for tag in catalog_entries[index][2]:
            mask |= 1 << tag_indexes[tag]
        catalog_tag_masks[index] = mask
        target_tag_mask |= mask

    duplicate_neighbors = {index: set() for index in catalog_order}
    for first_index, second_index in combinations(catalog_order, 2):
        if catalog_entries[first_index][2] & catalog_entries[second_index][2]:
            duplicate_neighbors[first_index].add(second_index)
            duplicate_neighbors[second_index].add(first_index)

    minimum_cost_required_indexes = set(must_keep_indexes).intersection(catalog_order)
    max_active_users = max(
        (catalog_active_users[index] for index in catalog_order),
        default=0,
    )
    visited_indexes: set[int] = set()
    for index in catalog_order:
        # 전사 핵심 도구 자동 보호: 전체 최대 활성 인원의 60% 이상이며,
        # 자신의 기능 태그를 완전히 대체할 수 있는 더 활성 높은 중복 도구가 없는 경우
        if (
            max_active_users > 0
            and catalog_active_users[index] * 5 >= max_active_users * 3
        ):
            neighbors = duplicate_neighbors[index]
            has_stronger_superset = any(
                catalog_active_users[neighbor] > catalog_active_users[index]
                and catalog_entries[index][2] <= catalog_entries[neighbor][2]
                for neighbor in neighbors
            )
            if not has_stronger_superset:
                minimum_cost_required_indexes.add(index)

        if index in visited_indexes or not duplicate_neighbors[index]:
            continue
        component: set[int] = set()
        pending = [index]
        while pending:
            current_index = pending.pop()
            if current_index in component:
                continue
            component.add(current_index)
            pending.extend(duplicate_neighbors[current_index] - component)
        visited_indexes.update(component)
        component_active_users = sum(
            catalog_active_users[component_index]
            for component_index in component
        )
        if component_active_users:
            minimum_cost_required_indexes.update(
                component_index
                for component_index in component
                if catalog_active_users[component_index] * 5
                >= component_active_users * 3
            )

    mandatory_tag_mask = 0
    for index in minimum_cost_required_indexes:
        mandatory_tag_mask |= catalog_tag_masks[index]

    optional_indexes = [
        index for index in catalog_order if index not in must_keep_indexes
    ]
    minimum_cost_optional_indexes = [
        index
        for index in catalog_order
        if index not in minimum_cost_required_indexes
    ]

    def make_greedy_set(removal_order: list[int]) -> set[int]:
        selected = set(catalog_order)
        for index in removal_order:
            remaining_mask = 0
            for remaining_index in selected:
                if remaining_index != index:
                    remaining_mask |= catalog_tag_masks[remaining_index]
            if remaining_mask & target_tag_mask == target_tag_mask:
                selected.remove(index)
        return selected

    stable_removal_order = sorted(
        optional_indexes,
        key=lambda index: (
            catalog_active_users[index],
            -catalog_trimmed_costs[index],
            catalog_entries[index][0].casefold(),
        ),
    )
    stable_indexes = make_greedy_set(stable_removal_order)

    @lru_cache(maxsize=None)
    def minimum_cover(
        uncovered_mask: int,
    ) -> tuple[int, int, tuple[int, ...]] | None:
        if uncovered_mask == 0:
            return (0, 0, ())

        uncovered_bits = [
            bit
            for bit in range(len(tag_order))
            if uncovered_mask & (1 << bit)
        ]
        chosen_bit = min(
            uncovered_bits,
            key=lambda bit: sum(
                bool(catalog_tag_masks[index] & (1 << bit))
                for index in minimum_cost_optional_indexes
            ),
        )
        if not any(
            catalog_tag_masks[index] & (1 << chosen_bit)
            for index in minimum_cost_optional_indexes
        ):
            return None

        best_result: tuple[int, int, tuple[int, ...]] | None = None
        for index in [
            candidate
            for candidate in minimum_cost_optional_indexes
            if catalog_tag_masks[candidate] & (1 << chosen_bit)
        ]:
            sub_result = minimum_cover(
                uncovered_mask & ~catalog_tag_masks[index]
            )
            if sub_result is None:
                continue
            selected_indexes = tuple(sorted((index, *sub_result[2])))
            result = (
                sub_result[0] + catalog_trimmed_costs[index],
                sub_result[1] + 1,
                selected_indexes,
            )
            if best_result is None or result < best_result:
                best_result = result
        return best_result

    minimum_result = minimum_cover(target_tag_mask & ~mandatory_tag_mask)
    if minimum_result is None:
        raise ValueError("The catalog tags cannot be covered by the available tools")
    minimum_cost_indexes = minimum_cost_required_indexes.union(minimum_result[2])

    candidates = [
        ("seat_cleanup", "좌석 정리형", set(catalog_order)),
        ("dedup_consolidation", "중복 통합형", stable_indexes),
        ("min_cost", "최소 금액형", minimum_cost_indexes),
    ]
    candidate_tools: list[dict[str, Any]] = []
    pricing_simulation: list[dict[str, int]] = []
    total_active_users = sum(tool_active_users.values())

    for set_id, (strategy_key, title, selected_indexes) in enumerate(
        candidates, start=1
    ):
        tools: list[str] = []
        removed: list[str] = []
        candidate_seat_trims: list[dict[str, Any]] = []
        monthly_cost = 0
        retained_active_users = 0

        for identity in tool_order:
            catalog_index = identity_to_catalog_index.get(identity)
            if catalog_index is None or catalog_index in selected_indexes:
                tools.append(tool_display_names[identity])
                retained_active_users += tool_active_users[identity]
                trim_saving = seat_saving_by_identity.get(identity, 0)
                monthly_cost += tool_costs[identity] - trim_saving
                if identity in seat_trim_by_identity:
                    candidate_seat_trims.append(dict(seat_trim_by_identity[identity]))
            else:
                removed.append(tool_display_names[identity])

        saving_rate = (
            (current_cost - monthly_cost) * 100 / current_cost
            if current_cost
            else 0.0
        )
        retention_rate = (
            retained_active_users * 100 / total_active_users
            if total_active_users
            else 100.0
        )
        if strategy_key == "seat_cleanup":
            fit_percent = (
                int(round(max(0, min(92, 60 + saving_rate * 0.5))))
                if saving_rate > 0
                else 60
            )
        elif strategy_key == "dedup_consolidation":
            fit_percent = int(
                round(max(0, min(96, retention_rate * 0.55 + saving_rate * 0.90)))
            )
        else:
            fit_percent = int(
                round(max(0, min(94, retention_rate * 0.45 + saving_rate * 0.85)))
            )

        candidate_tools.append(
            {
                "set_id": set_id,
                "strategy_key": strategy_key,
                "title": title,
                "tools": tools,
                "removed": removed,
                "seat_trims": candidate_seat_trims,
                "fit_percent": fit_percent,
            }
        )
        pricing_simulation.append(
            {
                "set_id": set_id,
                "monthly_cost_krw": int(monthly_cost),
                "monthly_saving_krw": int(current_cost - monthly_cost),
            }
        )

    return {
        "current_monthly_cost_krw": int(current_cost),
        "candidate_tools": candidate_tools,
        "pricing_simulation": pricing_simulation,
    }
