import pytest

from fileops import group_rows


def test_group_rows_ignores_empty_and_whitespace_numeric_values():
    rows = [
        {"department": "Engineering", "score": "91"},
        {"department": "Engineering", "score": "96"},
        {"department": "Engineering", "score": ""},
        {"department": "Engineering", "score": "   "},
        {"department": "Engineering", "score": None},
    ]

    result = group_rows(
        rows,
        by="department",
        aggregations={"score": "sum"},
    )

    assert result == [{"department": "Engineering", "score_sum": 187.0}]


def test_group_rows_count_ignores_missing_values():
    rows = [
        {"department": "Engineering", "score": 91},
        {"department": "Engineering", "score": ""},
        {"department": "Engineering", "score": None},
    ]

    result = group_rows(
        rows,
        by="department",
        aggregations={"score": "count"},
    )

    assert result == [{"department": "Engineering", "score_count": 1}]


def test_group_rows_returns_none_for_empty_numeric_group():
    rows = [{"department": "Research", "score": ""}]

    result = group_rows(
        rows,
        by="department",
        aggregations={"score": "mean"},
    )

    assert result == [{"department": "Research", "score_mean": None}]


def test_group_rows_still_rejects_non_numeric_values():
    rows = [{"department": "Engineering", "score": "unknown"}]

    with pytest.raises(TypeError, match="Column 'score' is not numeric"):
        group_rows(rows, by="department", aggregations={"score": "mean"})
