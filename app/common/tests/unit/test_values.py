# trace: FR-011, FR-012, FR-021, NFR-EN-04, ADDR-008
"""要求値の解釈・応答値の表現（ADDR-008）の単体テスト。

期待値の根拠：FR-011（ページ番号は1以上の整数）、FR-012（識別子として解釈できない値は対象なし）、
FR-021（在庫単位ID・数量は整数）、NFR-EN-04（画面・API で扱う日時は日本時間）。
"""
from datetime import date, datetime, timezone

import pytest

from common import values


# trace: FR-021, ADDR-008
@pytest.mark.parametrize("raw", [True, False, "1", 1.0, 1.5, [1], {"a": 1}])
def test_json_int_rejects_non_integer_json_values(raw):
    # 本文の int は JSON の整数だけ（真偽値・文字列・小数は不可）
    assert values.is_invalid(values.json_int(raw))


# trace: FR-021, ADDR-008
@pytest.mark.parametrize("raw", [0, 1, -3, 10])
def test_json_int_accepts_integers(raw):
    assert values.json_int(raw) == raw


# trace: FR-021, ADDR-008
def test_json_int_none_means_missing():
    assert values.json_int(None) is None


# trace: FR-011, ADDR-008
@pytest.mark.parametrize(("raw", "expected"), [("1", 1), (" 12 ", 12), ("007", 7), ("", None), ("  ", None), (None, None)])
def test_query_int_parses_half_width_digits(raw, expected):
    assert values.query_int(raw) == expected


# trace: FR-011, ADDR-008
@pytest.mark.parametrize("raw", ["-1", "1.0", "a", "１", "1e3", 5])
def test_query_int_rejects_non_digit_values(raw):
    # 半角数字だけでない値は整数でない（全角数字も不可）
    assert values.is_invalid(values.query_int(raw))


# trace: FR-011, ADDR-008
def test_query_int_huge_digit_string_is_out_of_range_not_error():
    # 巨大な桁数は範囲外の値として扱い、変換で例外にしない（SR-IMPL-001）
    assert values.query_int("9" * 5000) == values.OUT_OF_RANGE


# trace: FR-012, ADDR-008
@pytest.mark.parametrize(
    ("raw", "expected"),
    [("1", 1), (1, 1), ("9223372036854775807", 9223372036854775807), ("0001", 1)],
)
def test_identifier_accepts_positive_bigint(raw, expected):
    assert values.identifier(raw) == expected


# trace: FR-012, ADDR-008
@pytest.mark.parametrize(
    "raw",
    ["0", 0, "-1", "abc", "1.5", "9223372036854775808", "9" * 400, True, None, "１", " 1"],
)
def test_identifier_uninterpretable_or_out_of_range_is_none(raw):
    # 識別子として解釈できない値・範囲外は対象なしとして扱う
    assert values.identifier(raw) is None


# trace: FR-011, ADDR-008
def test_text_strips_surrounding_whitespace_including_full_width_space():
    assert values.text("\u3000 \t abc \n") == "abc"
    assert values.text(None) is None
    assert values.is_invalid(values.text(1))


# trace: FR-011, ADDR-008
def test_raw_text_keeps_whitespace_for_passwords():
    assert values.raw_text("  pass  ") == "  pass  "
    assert values.raw_text(None) is None
    assert values.is_invalid(values.raw_text(["x"]))


# trace: NFR-EN-04, ADDR-008
def test_iso_datetime_is_jst_seconds_with_offset():
    value = datetime(2027, 4, 1, 1, 2, 3, 456789, tzinfo=timezone.utc)
    assert values.iso_datetime(value) == "2027-04-01T10:02:03+09:00"
    assert values.iso_datetime(None) is None


# trace: NFR-EN-04, ADDR-008
def test_iso_date():
    assert values.iso_date(date(2027, 4, 1)) == "2027-04-01"
    assert values.iso_date(None) is None


# trace: FR-011, ADDR-008
def test_invalid_marker_is_falsy_and_distinct_from_none():
    assert not values.INVALID
    assert repr(values.INVALID) == "INVALID"
    assert values.is_invalid(values.INVALID)
    assert not values.is_invalid(None)
