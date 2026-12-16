# trace: ADDR-008
"""一覧の分割表示（受領指定2.1 Pagination、CMN-35、NFR-PF-08）。"""
from dataclasses import dataclass

from common import values

PAGE_FIELD = "page"


@dataclass(frozen=True)
class Page:
    results: list
    page: int
    page_size: int
    total_count: int

    @property
    def total_pages(self):
        if self.total_count == 0:
            return 0
        return (self.total_count + self.page_size - 1) // self.page_size

    @property
    def first_index(self):
        """表示中の先頭の件番号（1始まり）。0件の場合は0。"""
        return (self.page - 1) * self.page_size + 1 if self.results else 0

    @property
    def last_index(self):
        return (self.page - 1) * self.page_size + len(self.results) if self.results else 0


def parse_page(raw, errors):
    """ページ番号を解釈する。省略時は1。整数でない・1未満は入力エラーを errors に追加して None を返す。"""
    value = values.query_int(raw) if not isinstance(raw, int) else raw
    if value is None:
        return 1
    if values.is_invalid(value) or isinstance(value, bool) or value < 1:
        errors.add(PAGE_FIELD, "ページ番号は1以上の整数で指定してください。")
        return None
    return value


def paginate(queryset, page, page_size):
    """総件数と指定ページの要素を求める。総ページ数を超えるページは空の一覧（エラーにしない）。"""
    total = queryset.count()
    offset = (page - 1) * page_size
    if offset >= total:
        items = []
    else:
        items = list(queryset[offset:offset + page_size])
    return Page(results=items, page=page, page_size=page_size, total_count=total)


def page_payload(page, results):
    """API の応答形式 {results, page, page_size, total_count, total_pages}。"""
    return {
        "results": results,
        "page": page.page,
        "page_size": page.page_size,
        "total_count": page.total_count,
        "total_pages": page.total_pages,
    }
