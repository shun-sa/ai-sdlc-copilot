# trace: FR-041, NFR-SC-04, NFR-OM-11, AC-UC-011-004, ADDR-002, ADDR-006, ADDR-008, ADDR-010
"""注文一覧検索（管理者）の注文日（終了）の境界の結合試験（GAP_FILL：Web API／画面 → orders.services → DB）。

期待値は FR-041（注文日（開始）・注文日（終了）は年月日の形式の実在する日付で、両端の日を含む。E-041-01〜03 の判定順序）、
SCR-102-IN04・SCR-102-SC03（画面の注文日の範囲指定）、ADDR-008（判定順序・入力エラーの形式）、LOG-02（NFR-OM-11：
利用者が原因の入力ではエラーログを出さない）から導出する。9999-12-31 は実在する日付であり、上限のない通常の検索になる。
"""
import json
import re
from datetime import datetime

import pytest

from common.clock import JST
from common.tests.integration import _helpers as h

pytestmark = pytest.mark.django_db

DATE_ERROR = "日付を正しく入力してください。"


# trace: FR-041, ADDR-006
@pytest.fixture
def ordered(tmp_path, test_support):
    test_support.set_now(h.BASE_TIME)
    ok, _, err = h.load(tmp_path)
    assert ok, err
    buyer = h.api(h.BUYER_A)
    numbers = []
    for moment in (datetime(2027, 3, 31, 23, 59, 59, tzinfo=JST), datetime(2027, 4, 1, 0, 0, 0, tzinfo=JST),
                   datetime(2027, 4, 9, 12, 0, 0, tzinfo=JST)):
        test_support.set_now(moment)
        numbers.append(h.buy(buyer, ("MUG-001-WH", 1))["order_number"])
    test_support.set_now(h.BASE_TIME)
    return list(reversed(numbers))


# trace: FR-041, ADDR-008
def _search(client, **params):
    response = client.get("/api/admin/orders", params)
    assert response.status_code == 200, response.content
    return [row["order_number"] for row in response.json()["results"]]


# trace: FR-041, ADDR-002
def _screen_numbers(page):
    return list(dict.fromkeys(re.findall(r"PO-\d{8}", h.text(page))))


# trace: FR-041, NFR-SC-04, NFR-OM-11, AC-UC-011-004, ADDR-002, ADDR-008, ADDR-010
def test_order_date_to_9999_12_31_is_an_ordinary_search_on_api_and_screen(ordered):
    admin, screen = h.api(h.ADMIN_X), h.screen(h.ADMIN_X)
    newest_first = ordered
    with h.captured_logs() as lines:
        assert h.api().get("/api/admin/orders", {"ordered_to": "9999-12-31"}).status_code == 401
        buyer = h.api(h.BUYER_A).get("/api/admin/orders", {"ordered_to": "9999-12-31"})
        assert buyer.status_code == 403 and h.error_code(buyer) == "PERMISSION_DENIED"
        assert _search(admin) == newest_first
        assert _search(admin, ordered_to="9999-12-31") == newest_first
        assert _search(admin, ordered_to="9999-12-30") == newest_first
        assert _search(admin, ordered_from="2027-04-01", ordered_to="9999-12-31") == newest_first[:2]
        assert _search(admin, ordered_from="0001-01-01", ordered_to="9999-12-31") == newest_first
        assert _search(admin, ordered_from="9999-12-31", ordered_to="9999-12-31") == []
        assert _search(admin, ordered_from="9999-12-31") == []
        invalid = admin.get("/api/admin/orders", {"ordered_to": "10000-01-01"})
        assert invalid.status_code == 400
        assert [item["field"] for item in invalid.json()["error"]["details"]] == ["ordered_to"]
        page = screen.get("/admin/orders", {"ordered_to": "9999-12-31"})
        assert page.status_code == 200 and DATE_ERROR not in h.text(page)
        assert [number for number in _screen_numbers(page) if number in newest_first] == newest_first
        assert 'value="9999-12-31"' in h.text(page)
        both = screen.get("/admin/orders", {"ordered_from": "9999-12-31", "ordered_to": "9999-12-31"})
        assert both.status_code == 200 and DATE_ERROR not in h.text(both)
        assert not [number for number in _screen_numbers(both) if number in newest_first]
        ranged = screen.get("/admin/orders", {"ordered_from": "2027-04-01", "ordered_to": "9999-12-31"})
        assert [number for number in _screen_numbers(ranged) if number in newest_first] == newest_first[:2]
        assert h.screen(h.BUYER_A).get("/admin/orders", {"ordered_to": "9999-12-31"}).status_code == 403
    assert [event for event in (json.loads(line) for line in lines) if event.get("log_type") == "error"] == []
