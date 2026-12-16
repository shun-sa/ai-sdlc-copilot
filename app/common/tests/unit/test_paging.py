# trace: FR-011, FR-032, FR-040, FR-041, ADDR-008
"""一覧の分割表示（CMN-35）の単体テスト。

FR-011・FR-032・FR-041：1ページ20件、FR-040：1ページ50件。総ページ数＝総件数÷件数の切り上げ（0件は0）、
ページ番号が総ページ数を超える場合は0件の一覧（エラーにしない）、ページ番号が整数でない・1未満は入力エラー。
"""
import pytest

from common.errors import FieldErrors
from common.paging import Page, page_payload, paginate, parse_page


# trace: FR-011, FR-032, ADDR-008
class _FakeQuerySet:
    """件数と切出しだけを持つ一覧（DBアクセスを伴わない Stub）。"""

    def __init__(self, items):
        self.items = list(items)
        self.sliced = []

    def count(self):
        return len(self.items)

    def __getitem__(self, key):
        self.sliced.append(key)
        return self.items[key]


# trace: FR-011, FR-032, FR-041, ADDR-008
@pytest.mark.parametrize(("total", "size", "pages"), [(0, 20, 0), (1, 20, 1), (20, 20, 1), (21, 20, 2), (50, 50, 1),
                                                       (51, 50, 2)])
def test_total_pages_is_ceiling(total, size, pages):
    page = Page(results=[], page=1, page_size=size, total_count=total)
    assert page.total_pages == pages


# trace: FR-011, FR-032, ADDR-008
def test_paginate_returns_requested_slice():
    queryset = _FakeQuerySet(range(45))
    page = paginate(queryset, 2, 20)
    assert page.results == list(range(20, 40))
    assert page.total_count == 45
    assert page.total_pages == 3
    assert page.first_index == 21
    assert page.last_index == 40


# trace: FR-011, FR-032, ADDR-008
def test_paginate_last_partial_page():
    page = paginate(_FakeQuerySet(range(45)), 3, 20)
    assert page.results == list(range(40, 45))
    assert page.last_index == 45


# trace: FR-011, FR-032, FR-041, ADDR-008
def test_paginate_beyond_last_page_is_empty_not_error():
    queryset = _FakeQuerySet(range(5))
    page = paginate(queryset, 2, 20)
    assert page.results == []
    assert page.total_count == 5
    assert page.total_pages == 1
    assert page.first_index == 0
    assert page.last_index == 0
    assert queryset.sliced == []


# trace: FR-011, FR-032, ADDR-008
@pytest.mark.parametrize(("raw", "expected"), [(None, 1), ("", 1), ("1", 1), ("3", 3), (2, 2)])
def test_parse_page_accepts_omitted_and_positive(raw, expected):
    errors = FieldErrors()
    assert parse_page(raw, errors) == expected
    assert not errors


# trace: FR-011, FR-032, FR-040, FR-041, ADDR-008
@pytest.mark.parametrize("raw", ["0", "-1", "abc", "1.5", 0, True])
def test_parse_page_rejects_non_positive_or_non_integer(raw):
    errors = FieldErrors()
    assert parse_page(raw, errors) is None
    assert errors.details == [{"field": "page", "reason": "ページ番号は1以上の整数で指定してください。"}]


# trace: FR-011, FR-040, ADDR-008
def test_page_payload_shape():
    page = Page(results=[1, 2], page=1, page_size=50, total_count=2)
    assert page_payload(page, ["a", "b"]) == {"results": ["a", "b"], "page": 1, "page_size": 50, "total_count": 2,
                                               "total_pages": 1}
