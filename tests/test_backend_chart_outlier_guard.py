import pandas as pd

import backend


METRIC_COLUMNS = ["월간 구독 비용(원)", "월간 추정 낭비 금액(원)"]


def test_prepare_chart_display_data_caps_extreme_values_but_preserves_originals():
    chart_data = pd.DataFrame(
        {
            "서비스명": ["A", "B", "C", "D", "Extreme"],
            METRIC_COLUMNS[0]: [100, 120, 110, 720, 1e15],
            METRIC_COLUMNS[1]: [40, 50, 45, 300, 1e14],
        }
    )

    (
        display_data,
        axis_limit,
        outlier_services,
        service_order,
        outlier_labels,
    ) = backend.prepare_chart_display_data(chart_data, METRIC_COLUMNS)

    assert axis_limit is not None
    assert outlier_services == ["Extreme"]
    assert service_order == ["A", "B", "C", "D", "Extreme"]
    assert axis_limit == 720
    regular_rows = display_data[display_data["서비스명"] == "D"]
    assert regular_rows["표시 금액"].tolist() == [720, 300]
    assert regular_rows["초과 표시 끝"].tolist() == [720, 300]
    assert not regular_rows["축 범위 초과"].any()
    extreme_rows = display_data[display_data["서비스명"] == "Extreme"]
    assert extreme_rows["표시 금액"].max() == axis_limit
    assert extreme_rows["초과 표시 끝"].eq(axis_limit * 1.04).all()
    assert extreme_rows["금액"].max() == 1e15
    assert extreme_rows["축 범위 초과"].all()
    assert outlier_labels == [
        ("Extreme", METRIC_COLUMNS[0], "≈1,000조원"),
        ("Extreme", METRIC_COLUMNS[1], "≈100조원"),
    ]


def test_prepare_chart_display_data_keeps_axis_for_normal_values():
    chart_data = pd.DataFrame(
        {
            "서비스명": ["A", "B", "C"],
            METRIC_COLUMNS[0]: [100, 200, 150],
            METRIC_COLUMNS[1]: [40, 80, 60],
        }
    )

    display_data, axis_limit, outlier_services, _, outlier_labels = (
        backend.prepare_chart_display_data(chart_data, METRIC_COLUMNS)
    )

    assert axis_limit is None
    assert outlier_services == []
    assert display_data["표시 금액"].equals(display_data["금액"])
    assert display_data["초과 표시 끝"].equals(display_data["표시 금액"])
    assert not display_data["축 범위 초과"].any()
    assert outlier_labels == []
