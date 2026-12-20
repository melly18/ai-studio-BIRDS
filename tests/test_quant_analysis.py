import pytest
import pandas as pd

"""
calculate_seat_leakage 함수에 대한 단위 테스트를 수행한다.
정상 1건, 경계 1건, 예외 1건을 테스트한다.
"""
from core.quant_analysis import (
    SeatLeakage,
    calculate_seat_leakage,
    simulate_cost_optimization,
)

def test_calculate_leakage_normal():   #정상 케이스 테스트
    clean_df = pd.DataFrame([
        {
            "tx_id": "TX-0001",
            "billing_date": "2026-10-05",
            "service_name": "Figma",
            "department": "디자인",
            "billing_cycle": "월간",
            "seat_count": 10,
            "active_users": 4,
            "billing_amount_krw": 150000,
            "card_holder_pii": "[REDACTED]",
            "monthly_cost_krw": 150000
        },
        {
            "tx_id": "TX-0002",
            "billing_date": "2026-10-06",
            "service_name": "Jira",
            "department": "개발",
            "billing_cycle": "월간",
            "seat_count": 20,
            "active_users": 15,
            "billing_amount_krw": 200000,
            "card_holder_pii": "[REDACTED]",
            "monthly_cost_krw": 200000
        },
        {
            "tx_id": "TX-0003",
            "billing_date": "2026-10-07",
            "service_name": "Figma",
            "department": "마케팅",
            "billing_cycle": "연간",
            "seat_count": 5,
            "active_users": 3,
            "billing_amount_krw": 900000,
            "card_holder_pii": "[REDACTED]",
            "monthly_cost_krw": 75000
        }
    ])

    result = calculate_seat_leakage(clean_df)

    assert len(result) == 2
    assert result[0] == SeatLeakage(service_name="Figma", inactive_seats=8, wasted_spend=120000)
    assert result[1] == SeatLeakage(service_name="Jira", inactive_seats=5, wasted_spend=50000)

def test_calculate_leakage_zero_seats():  #경계 케이스 테스트: 유휴 좌석이 0인 경우
    clean_df = pd.DataFrame([
        {
            "tx_id": "TX-0001",
            "billing_date": "2026-10-05",
            "service_name": "Figma",
            "department": "디자인",
            "billing_cycle": "월간",
            "seat_count": 10,
            "active_users": 10,
            "billing_amount_krw": 150000,
            "card_holder_pii": "[REDACTED]",
            "monthly_cost_krw": 150000
        }
    ])

    result = calculate_seat_leakage(clean_df)

    assert result == [SeatLeakage(service_name="Figma", inactive_seats=0, wasted_spend=0)]

def test_calculate_leakage_excess_users():   #예외 케이스 테스트: 유휴 좌석이 음수인 경우
    clean_df = pd.DataFrame([
        {
            "tx_id": "TX-0001",
            "billing_date": "2026-10-05",
            "service_name": "Figma",
            "department": "디자인",
            "billing_cycle": "월간",
            "seat_count": 5,
            "active_users": 7,
            "billing_amount_krw": 100000,
            "card_holder_pii": "[REDACTED]",
            "monthly_cost_krw": 100000
        }
    ])

    with pytest.raises(ValueError):
        calculate_seat_leakage(clean_df)

"""
calculate_seat_leakage 함수에 대한 단위 테스트를 수행한다.
정상 2건, 경계 1건, 예외 2건을 테스트한다.
"""
from core.quant_analysis import detect_duplicate_tags


def test_detect_duplicate_tags_case_1():
    clean_df = pd.DataFrame(
        [
            {"service_name": "Notion"},
            {"service_name": "Jira"},
            {"service_name": "ClickUp"},
        ]
    )
    catalog = {
        "tools": [
            {
                "tool_id": "notion",
                "service_name": "Notion",
                "aliases": ["노션", "notion", "NOTION"],
                "category_tags": [
                    "documentation",
                    "project_management",
                    "knowledge_management",
                ],
            },
            {
                "tool_id": "jira",
                "service_name": "Jira",
                "aliases": ["지라", "jira", "JIRA"],
                "category_tags": [
                    "project_management",
                    "task_tracking",
                    "development",
                ],
            },
            {
                "tool_id": "clickup",
                "service_name": "ClickUp",
                "aliases": ["클릭업", "clickup", "CLICKUP"],
                "category_tags": ["project_management", "documentation"],
            },
        ]
    }

    assert detect_duplicate_tags(clean_df, catalog) == [
        {"tools": {"Notion", "Jira"}, "common_tags": {"project_management"}},
        {"tools": {"Notion", "ClickUp"}, "common_tags": {"documentation", "project_management"}},
        {"tools": {"Jira", "ClickUp"}, "common_tags": {"project_management"}},
    ]


def test_detect_duplicate_tags_case_2():
    clean_df = pd.DataFrame(
        [{"service_name": "Figma"}, {"service_name": "Jira"}]
    )
    catalog = {
        "tools": [
            {
                "tool_id": "figma",
                "service_name": "Figma",
                "aliases": ["피그마", "figma", "FIGMA"],
                "category_tags": ["design", "prototyping", "whiteboarding"],
            },
            {
                "tool_id": "jira",
                "service_name": "Jira",
                "aliases": ["지라", "jira", "JIRA"],
                "category_tags": [
                    "project_management",
                    "task_tracking",
                    "development",
                ],
            },
        ]
    }

    assert detect_duplicate_tags(clean_df, catalog) == []


def test_detect_duplicate_tags_case_3():
    clean_df = pd.DataFrame(
        [
            {"service_name": "Figma"},
            {"service_name": "Jira"},
            {"service_name": "ClickUp"},
        ]
    )
    catalog = {
        "tools": [
            {
                "tool_id": "figma",
                "service_name": "Figma",
                "aliases": ["피그마", "figma", "FIGMA"],
                "category_tags": ["design", "prototyping", "whiteboarding"],
            },
            {
                "tool_id": "jira",
                "service_name": "Jira",
                "aliases": ["지라", "jira", "JIRA"],
                "category_tags": [
                    "project_management",
                    "task_tracking",
                    "development",
                ],
            },
            {
                "tool_id": "clickup",
                "service_name": "ClickUp",
                "aliases": ["클릭업", "clickup", "CLICKUP"],
                "category_tags": [
                    "project_management",
                    "task_tracking",
                    "documentation",
                ],
            },
        ]
    }

    assert detect_duplicate_tags(clean_df, catalog) == [
        {"tools": {"Jira", "ClickUp"}, "common_tags": {"project_management", "task_tracking"}}
    ]


def test_detect_duplicate_tags_case_4():
    clean_df = pd.DataFrame()
    catalog = {
        "tools": [
            {
                "tool_id": "figma",
                "service_name": "Figma",
                "aliases": ["피그마", "figma", "FIGMA"],
                "category_tags": ["design", "prototyping", "whiteboarding"],
            }
        ]
    }

    assert detect_duplicate_tags(clean_df, catalog) == []


def test_detect_duplicate_tags_case_5():
    clean_df = pd.DataFrame(
        [
            {"service_name": "Notion"},
            {"service_name": "Jira"},
            {"service_name": "ClickUp"},
        ]
    )

    assert detect_duplicate_tags(clean_df, {"tools": []}) == []


def _cost_optimization_sample() -> tuple[pd.DataFrame, dict]:
    """10개 SaaS의 입력값과 겹치는 기능 태그를 직접 정의한다."""
    clean_df = pd.DataFrame(
        [
            {
                "service_name": "Asana",
                "seat_count": 4,
                "active_users": 1,
                "monthly_cost_krw": 56000,
            },
            {
                "service_name": "Notion",
                "seat_count": 3,
                "active_users": 1,
                "monthly_cost_krw": 42000,
            },
            {
                "service_name": "Microsoft Teams",
                "seat_count": 1,
                "active_users": 0,
                "monthly_cost_krw": 17000,
            },
            {
                "service_name": "ZOOM",
                "seat_count": 6,
                "active_users": 4,
                "monthly_cost_krw": 180000,
            },
            {
                "service_name": "Jira ",
                "seat_count": 12,
                "active_users": 10,
                "monthly_cost_krw": 211200,
            },
            {
                "service_name": "Linear",
                "seat_count": 16,
                "active_users": 5,
                "monthly_cost_krw": 230400,
            },
            {
                "service_name": "Canva",
                "seat_count": 6,
                "active_users": 6,
                "monthly_cost_krw": 102000,
            },
            {
                "service_name": "Figma",
                "seat_count": 10,
                "active_users": 6,
                "monthly_cost_krw": 180000,
            },
            {
                "service_name": "Slack",
                "seat_count": 5,
                "active_users": 4,
                "monthly_cost_krw": 110000,
            },
            {
                "service_name": "ClickUp",
                "seat_count": 4,
                "active_users": 4,
                "monthly_cost_krw": 40000,
            },
        ]
    )
    catalog = {
        "tools": [
            {
                "tool_id": "asana",
                "service_name": "Asana",
                "aliases": ["아사나", "asana"],
                "category_tags": [
                    "project_management",
                    "task_tracking",
                    "automation",
                ],
            },
            {
                "tool_id": "notion",
                "service_name": "Notion",
                "aliases": ["노션", "notion", "NOTION"],
                "category_tags": [
                    "documentation",
                    "project_management",
                    "knowledge_management",
                ],
            },
            {
                "tool_id": "microsoft_teams",
                "service_name": "Microsoft Teams",
                "aliases": ["팀즈", "마이크로소프트 팀즈", "microsoft teams"],
                "category_tags": [
                    "chat",
                    "video_conferencing",
                    "file_sharing",
                ],
            },
            {
                "tool_id": "zoom",
                "service_name": "Zoom",
                "aliases": ["줌", "zoom"],
                "category_tags": ["video_conferencing", "chat"],
            },
            {
                "tool_id": "jira",
                "service_name": "Jira",
                "aliases": ["지라", "jira", "JIRA"],
                "category_tags": [
                    "project_management",
                    "task_tracking",
                    "development",
                ],
            },
            {
                "tool_id": "linear",
                "service_name": "Linear",
                "aliases": ["리니어", "linear"],
                "category_tags": [
                    "project_management",
                    "task_tracking",
                    "development",
                ],
            },
            {
                "tool_id": "canva",
                "service_name": "Canva",
                "aliases": ["캔바", "canva"],
                "category_tags": ["design", "marketing"],
            },
            {
                "tool_id": "figma",
                "service_name": "Figma",
                "aliases": ["피그마", "figma", "FIGMA"],
                "category_tags": ["design", "prototyping", "whiteboarding"],
            },
            {
                "tool_id": "slack",
                "service_name": "Slack",
                "aliases": ["슬랙", "slack", "SLACK"],
                "category_tags": ["chat", "file_sharing", "automation"],
            },
            {
                "tool_id": "clickup",
                "service_name": "ClickUp",
                "aliases": ["클릭업", "clickup"],
                "category_tags": [
                    "project_management",
                    "task_tracking",
                    "documentation",
                ],
            },
        ]
    }
    return clean_df, catalog


def test_simulate_cost_optimization_builds_three_strategy_candidates():
    clean_df, catalog = _cost_optimization_sample()

    result = simulate_cost_optimization(clean_df, catalog)

    assert [c["strategy_key"] for c in result["candidate_tools"]] == [
        "seat_cleanup",
        "dedup_consolidation",
        "min_cost",
    ]
    candidates = {candidate["title"]: candidate for candidate in result["candidate_tools"]}
    assert set(candidates) == {"좌석 정리형", "중복 통합형", "최소 금액형"}
    assert candidates["좌석 정리형"]["strategy_key"] == "seat_cleanup"
    assert candidates["중복 통합형"]["strategy_key"] == "dedup_consolidation"
    assert candidates["최소 금액형"]["strategy_key"] == "min_cost"

    stable_tools = set(candidates["중복 통합형"]["tools"])
    value_tools = set(candidates["최소 금액형"]["tools"])
    jira = clean_df[clean_df["service_name"].str.strip().str.casefold() == "jira"].iloc[0]
    linear = clean_df[
        clean_df["service_name"].str.strip().str.casefold() == "linear"
    ].iloc[0]
    assert jira["active_users"] > linear["active_users"]
    assert jira["seat_count"] < linear["seat_count"]
    assert jira["monthly_cost_krw"] < linear["monthly_cost_krw"]
    assert "Jira" in stable_tools
    assert "Linear" not in stable_tools
    assert "Jira" in value_tools
    assert "Linear" not in value_tools
    assert "Slack" in stable_tools
    assert "Microsoft Teams" not in stable_tools
    assert "Microsoft Teams" in value_tools
    assert "Slack" not in value_tools

    used_names = {
        name.strip().casefold() for name in clean_df["service_name"]
    }
    original_tags = set()
    for tool in catalog["tools"]:
        catalog_names = {
            tool["service_name"].casefold(),
            *(alias.casefold() for alias in tool["aliases"]),
        }
        if not used_names.isdisjoint(catalog_names):
            original_tags.update(tool["category_tags"])

    catalog_tags = {
        tool["service_name"]: set(tool["category_tags"])
        for tool in catalog["tools"]
    }
    for candidate in candidates.values():
        covered_tags = set().union(
            *(catalog_tags[name] for name in candidate["tools"])
        )
        assert original_tags <= covered_tags
        # 유지 도구에 유휴 좌석이 있으면 3개 전략 모두 seat_trims를 적용한다.
        assert candidate["seat_trims"]
        assert 0 < candidate["fit_percent"] <= 100
        kept_set = set(candidate["tools"])
        assert all(trim["service"] in kept_set for trim in candidate["seat_trims"])

    assert candidates["좌석 정리형"]["removed"] == []
    pricing_by_id = {p["set_id"]: p for p in result["pricing_simulation"]}
    assert (
        pricing_by_id[1]["monthly_saving_krw"]
        <= pricing_by_id[2]["monthly_saving_krw"]
        <= pricing_by_id[3]["monthly_saving_krw"]
    )


def test_simulate_cost_optimization_saving_matches_set_id():
    clean_df, catalog = _cost_optimization_sample()

    result = simulate_cost_optimization(clean_df, catalog)

    candidates_by_id = {
        candidate["set_id"]: candidate for candidate in result["candidate_tools"]
    }
    pricing_by_id = {
        pricing["set_id"]: pricing for pricing in result["pricing_simulation"]
    }
    assert set(candidates_by_id) == {1, 2, 3}
    assert set(candidates_by_id) == set(pricing_by_id)
    assert result["current_monthly_cost_krw"] == 1168600
    for set_id, pricing in pricing_by_id.items():
        assert set_id in candidates_by_id
        assert pricing["monthly_saving_krw"] == (
            result["current_monthly_cost_krw"] - pricing["monthly_cost_krw"]
        )


def test_simulate_cost_optimization_empty_df_returns_zero():
    result = simulate_cost_optimization(pd.DataFrame(), {"tools": []})

    assert result == {
        "current_monthly_cost_krw": 0,
        "candidate_tools": [],
        "pricing_simulation": [],
    }


def test_simulate_cost_optimization_trims_seats_at_csv_unit_cost():
    clean_df = pd.DataFrame([{
        "service_name": "Tool A",
        "seat_count": 10,
        "active_users": 6,
        "monthly_cost_krw": 100000,
    }])
    catalog = {"tools": [{
        "service_name": "Tool A",
        "aliases": [],
        "category_tags": ["chat"],
    }]}

    result = simulate_cost_optimization(clean_df, catalog)

    seat_candidate = result["candidate_tools"][0]
    pricing = result["pricing_simulation"][0]
    assert seat_candidate["seat_trims"] == [{
        "service": "Tool A",
        "from_seats": 10,
        "to_seats": 6,
        "monthly_saving_krw": 40000,
    }]
    assert 0 < seat_candidate["fit_percent"] <= 100
    assert pricing["monthly_cost_krw"] == 60000
    assert pricing["monthly_saving_krw"] == 40000


def test_min_cost_keeps_tools_with_at_least_sixty_percent_active_users():
    clean_df = pd.DataFrame([
        {
            "service_name": "Higher Usage",
            "seat_count": 10,
            "active_users": 6,
            "monthly_cost_krw": 100000,
        },
        {
            "service_name": "Lower Cost",
            "seat_count": 10,
            "active_users": 4,
            "monthly_cost_krw": 10000,
        },
    ])
    catalog = {"tools": [
        {
            "service_name": "Higher Usage",
            "aliases": [],
            "category_tags": ["chat"],
        },
        {
            "service_name": "Lower Cost",
            "aliases": [],
            "category_tags": ["chat"],
        },
    ]}

    result = simulate_cost_optimization(clean_df, catalog)

    minimum_cost = next(
        candidate
        for candidate in result["candidate_tools"]
        if candidate["strategy_key"] == "min_cost"
    )
    assert minimum_cost["tools"] == ["Higher Usage"]
    assert minimum_cost["removed"] == ["Lower Cost"]
    assert minimum_cost["seat_trims"] == [{
        "service": "Higher Usage",
        "from_seats": 10,
        "to_seats": 6,
        "monthly_saving_krw": 40000,
    }]


def test_min_cost_protects_company_wide_core_tools_even_in_chained_graph():
    """태그가 연쇄로 묶여도 전사 핵심 도구(최대 활성 인원의 60% 이상)는 min_cost에서 보호된다."""
    clean_df = pd.DataFrame([
        {"service_name": "Google Workspace", "seat_count": 30, "active_users": 28, "monthly_cost_krw": 540000},
        {"service_name": "Slack", "seat_count": 30, "active_users": 27, "monthly_cost_krw": 330000},
        {"service_name": "Microsoft 365", "seat_count": 6, "active_users": 4, "monthly_cost_krw": 102000},
        {"service_name": "Microsoft Teams", "seat_count": 6, "active_users": 1, "monthly_cost_krw": 102000},
        {"service_name": "Dropbox", "seat_count": 4, "active_users": 1, "monthly_cost_krw": 60000},
    ])
    catalog = {"tools": [
        {"service_name": "Google Workspace", "aliases": [], "category_tags": ["email", "cloud_storage", "video_conferencing", "file_sharing"]},
        {"service_name": "Slack", "aliases": [], "category_tags": ["chat", "file_sharing", "automation"]},
        {"service_name": "Microsoft 365", "aliases": [], "category_tags": ["email", "cloud_storage"]},
        {"service_name": "Microsoft Teams", "aliases": [], "category_tags": ["chat", "video_conferencing", "file_sharing"]},
        {"service_name": "Dropbox", "aliases": [], "category_tags": ["cloud_storage", "file_sharing"]},
    ]}

    result = simulate_cost_optimization(clean_df, catalog, must_keep=None)
    minimum_cost = next(
        c for c in result["candidate_tools"] if c["strategy_key"] == "min_cost"
    )
    assert "Google Workspace" in minimum_cost["tools"]
    assert "Slack" in minimum_cost["tools"]
    assert "Microsoft Teams" in minimum_cost["removed"]


def test_simulate_cost_optimization_requires_seat_count():
    clean_df, catalog = _cost_optimization_sample()

    with pytest.raises(KeyError, match="seat_count"):
        simulate_cost_optimization(clean_df.drop(columns=["seat_count"]), catalog)


def test_simulate_cost_optimization_keeps_must_keep_and_uncataloged_tools():
    clean_df, catalog = _cost_optimization_sample()
    uncataloged_cost = 32100
    clean_df.loc[len(clean_df)] = {
        "service_name": "Uncatalogued Data Tool",
        "seat_count": 7,
        "active_users": 3,
        "monthly_cost_krw": uncataloged_cost,
    }

    result = simulate_cost_optimization(clean_df, catalog, must_keep=["Slack"])

    assert result["current_monthly_cost_krw"] == 1168600 + uncataloged_cost
    slack_trimmed = 110000 - int(round(110000 * 1 / 5))
    uncataloged_trimmed = uncataloged_cost - int(round(uncataloged_cost * 4 / 7))
    for candidate in result["candidate_tools"]:
        assert "Slack" in candidate["tools"]
        assert "Uncatalogued Data Tool" in candidate["tools"]
        assert "Slack" not in candidate["removed"]
        assert "Uncatalogued Data Tool" not in candidate["removed"]
    for pricing in result["pricing_simulation"]:
        assert pricing["monthly_cost_krw"] >= slack_trimmed + uncataloged_trimmed
