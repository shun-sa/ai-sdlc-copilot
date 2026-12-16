# trace: FR-020, FR-021, FR-022, FR-023, FR-024, FR-025, FR-026, FR-030, AC-UC-004-001, AC-UC-004-002, AC-UC-004-003, AC-UC-004-005, AC-UC-004-006, AC-UC-004-007, AC-UC-004-009, AC-UC-004-010, AC-UC-004-011, AC-UC-004-012, AC-UC-004-013, AC-UC-004-014, AC-UC-004-015, AC-UC-004-016, AC-UC-004-017, AC-UC-004-018, AC-UC-004-020, AC-UC-004-025, AC-UC-004-027, AC-UC-005-001, AC-UC-005-002, AC-UC-005-003, AC-UC-005-004, AC-UC-005-005, AC-UC-005-008, AC-UC-005-009, AC-UC-005-010, AC-UC-005-011, AC-UC-005-012, AC-UC-005-014, AC-UC-005-015, AC-UC-005-016, AC-UC-005-017, AC-UC-005-018, AC-UC-005-019, AC-UC-005-020, AC-UC-005-021, AC-UC-005-022, ADDR-008, ADDR-003, ADDR-006, ADDR-002
"""カート・クーポン・金額計算の結合試験（Web API → cart.services → pricing → catalog・DB）。

期待値は FR-020〜FR-026 と UC-004・UC-005 の AC（金額は要件の式・例で手計算）、ADDR-008 のエラーコード・context から導出する。
"""
from datetime import timedelta

import pytest

from cart.models import Cart, CartItem
from common.tests.integration import _helpers as h

pytestmark = pytest.mark.django_db

EXTRA_PRODUCTS = [
    {"code": "BRD-003", "name": "木製まな板", "description": "", "category_codes": ["kitchen"],
     "registered_at": "2027-03-09T10:00:00+09:00"},
    {"code": "CNT-004", "name": "保存容器", "description": "", "category_codes": ["kitchen"],
     "registered_at": "2027-03-09T11:00:00+09:00"},
    {"code": "POT-005", "name": "ミルクパン", "description": "", "category_codes": ["kitchen"],
     "registered_at": "2027-03-09T12:00:00+09:00"},
    {"code": "BWL-007", "name": "磁器ボウル", "description": "", "category_codes": ["kitchen"],
     "registered_at": "2027-03-09T13:00:00+09:00"},
    {"code": "CLO-002", "name": "綿ふきん", "description": "", "category_codes": ["kitchen"],
     "registered_at": "2027-03-09T14:00:00+09:00"},
    {"code": "SET-011", "name": "食器セット", "description": "", "category_codes": ["kitchen"],
     "registered_at": "2027-03-09T15:00:00+09:00"},
]
EXTRA_SKUS = [
    {"sku": "BRD-003-L", "product_code": "BRD-003", "supplier_code": "SUP-IT2", "spec_name": "Lサイズ",
     "price": 4999, "stock_quantity": 20},
    {"sku": "CNT-004-S", "product_code": "CNT-004", "supplier_code": "SUP-IT1", "spec_name": "Sサイズ",
     "price": 2500, "stock_quantity": 20},
    {"sku": "POT-005-S", "product_code": "POT-005", "supplier_code": "SUP-IT1", "spec_name": "16cm",
     "price": 1850, "stock_quantity": 20},
    {"sku": "BWL-007-WH", "product_code": "BWL-007", "supplier_code": "SUP-IT1", "spec_name": "ホワイト",
     "price": 1999, "stock_quantity": 20},
    {"sku": "CLO-002-WH", "product_code": "CLO-002", "supplier_code": "SUP-IT1", "spec_name": "ホワイト",
     "price": 400, "stock_quantity": 20},
    {"sku": "SET-011-A", "product_code": "SET-011", "supplier_code": "SUP-IT1", "spec_name": "A",
     "price": 3000, "stock_quantity": 20},
]
EXTRA_COUPONS = [
    {"code": "OFF15", "name": "15%オフ", "discount_type": "percentage", "discount_value": 15,
     "valid_from": "2027-04-01T00:00:00+09:00", "valid_to": "2027-04-30T23:59:59+09:00"},
]
ZERO = {"subtotal": 0, "discount_amount": 0, "discounted_subtotal": 0, "shipping_fee": 0, "tax_amount": 0,
        "total_amount": 0}


# trace: FR-020, ADDR-006
@pytest.fixture
def shop(tmp_path, test_support):
    test_support.set_now(h.BASE_TIME)
    ok, _, err = h.load(tmp_path, h.definition(extra_products=EXTRA_PRODUCTS, extra_skus=EXTRA_SKUS,
                                               extra_coupons=EXTRA_COUPONS))
    assert ok, err
    return test_support


# trace: FR-026
def _amounts(body):
    return {key: body[key] for key in ZERO}


# trace: FR-022
def _item_id(body, code):
    return next(row["cart_item_id"] for row in body["items"] if row["sku"] == code)


# trace: FR-020, AC-UC-004-020, ADDR-002
def test_cart_inquiry_creates_exactly_one_empty_active_cart(shop):
    client = h.api(h.BUYER_A)
    first = client.get("/api/cart")
    assert first.status_code == 200
    assert first.json()["items"] == [] and first.json()["coupon"] is None and first.json()["total_quantity"] == 0
    assert _amounts(first.json()) == ZERO
    assert "cart_id" not in first.json() and "status" not in first.json()
    assert client.get("/api/cart").json() == first.json()
    assert Cart.objects.filter(user_id=h.user_id(h.BUYER_A), status="active").count() == 1


# trace: FR-021, AC-UC-004-001, AC-UC-004-002, AC-UC-004-003, AC-UC-004-007, AC-UC-004-009, AC-UC-004-010, AC-UC-004-012, AC-UC-004-013, AC-UC-004-027, ADDR-008
def test_add_item_merges_quantity_and_enforces_limit_stock_and_visibility_rules(shop):
    client = h.api(h.BUYER_A)
    first = h.add_item(client, "MUG-001-BL", 8)
    assert first.status_code == 200
    line = first.json()["items"][0]
    assert (line["sku"], line["quantity"], line["unit_price"], line["line_amount"], line["stock_quantity"]) == (
        "MUG-001-BL", 8, 1500, 12000, 20)
    over = h.add_item(client, "MUG-001-BL", 3)
    assert over.status_code == 409 and h.error_code(over) == "QUANTITY_LIMIT_EXCEEDED"
    assert over.json()["error"]["context"] == {"sku_id": h.sku("MUG-001-BL").pk, "max_quantity": 10,
                                               "current_quantity": 8, "requested_quantity": 11}
    merged = h.add_item(client, "MUG-001-BL", 2)
    assert merged.status_code == 200 and [row["quantity"] for row in merged.json()["items"]] == [10]
    other_sku = h.add_item(client, "MUG-001-WH", 10)
    assert other_sku.status_code == 200 and other_sku.json()["total_quantity"] == 20
    shortage = h.add_item(client, "TRV-009-NA", 2)
    assert shortage.status_code == 409 and h.error_code(shortage) == "INSUFFICIENT_STOCK"
    assert shortage.json()["error"]["context"] == {"items": [{"sku_id": h.sku("TRV-009-NA").pk, "sku": "TRV-009-NA",
                                                              "requested_quantity": 2, "stock_quantity": 1}]}
    assert h.error_code(h.add_item(client, "GLS-003-L", 1)) == "INSUFFICIENT_STOCK"
    assert h.error_code(h.add_item(client, "TRV-009-NA", 11)) == "QUANTITY_LIMIT_EXCEEDED"
    assert h.add_item(client, "TRV-009-NA", 1).status_code == 200
    assert h.error_code(h.add_item(client, "HID-004-BK", 1)) == "NOT_FOUND"
    missing = client.post("/api/cart/items", {"sku_id": 999999, "quantity": 1}, format="json")
    assert missing.status_code == 404
    malformed = client.post("/api/cart/items", {"sku_id": 999999, "quantity": 0}, format="json")
    assert malformed.status_code == 400 and h.error_code(malformed) == "VALIDATION_ERROR"
    assert h.error_code(client.post("/api/cart/items", {"sku_id": "1", "quantity": True}, format="json")) == \
        "VALIDATION_ERROR"
    assert (h.sku("MUG-001-BL").stock_quantity, h.sku("TRV-009-NA").stock_quantity) == (20, 1)


# trace: FR-022, FR-026, AC-UC-004-005, AC-UC-004-006, AC-UC-004-011, AC-UC-004-014, AC-UC-004-018, ADDR-008
def test_change_quantity_recalculates_and_rejects_limit_stock_and_foreign_items(shop):
    client = h.api(h.BUYER_A)
    body = h.add_item(client, "CNT-004-S", 1).json()
    assert _amounts(body) == {"subtotal": 2500, "discount_amount": 0, "discounted_subtotal": 2500,
                              "shipping_fee": 500, "tax_amount": 300, "total_amount": 3300}
    item = _item_id(body, "CNT-004-S")
    changed = client.patch(f"/api/cart/items/{item}", {"quantity": 2}, format="json")
    assert changed.status_code == 200
    assert changed.json()["items"][0]["line_amount"] == 5000
    assert _amounts(changed.json()) == {"subtotal": 5000, "discount_amount": 0, "discounted_subtotal": 5000,
                                        "shipping_fee": 0, "tax_amount": 500, "total_amount": 5500}
    assert client.patch(f"/api/cart/items/{item}", {"quantity": 10}, format="json").status_code == 200
    limit = client.patch(f"/api/cart/items/{item}", {"quantity": 11}, format="json")
    assert h.error_code(limit) == "QUANTITY_LIMIT_EXCEEDED"
    assert limit.json()["error"]["context"]["current_quantity"] == 10
    assert limit.json()["error"]["context"]["requested_quantity"] == 11
    target = h.sku("CNT-004-S")
    target.stock_quantity = 4
    target.save()
    shortage = client.patch(f"/api/cart/items/{item}", {"quantity": 5}, format="json")
    assert h.error_code(shortage) == "INSUFFICIENT_STOCK"
    assert CartItem.objects.get(pk=item).quantity == 10
    other = h.api(h.BUYER_B)
    foreign = other.patch(f"/api/cart/items/{item}", {"quantity": 1}, format="json")
    assert foreign.status_code == 404 and h.error_code(foreign) == "NOT_FOUND"
    assert other.delete(f"/api/cart/items/{item}").status_code == 404
    assert client.patch("/api/cart/items/999999", {"quantity": 1}, format="json").status_code == 404
    assert client.patch("/api/cart/items/999999", {"quantity": "x"}, format="json").status_code == 400
    assert CartItem.objects.get(pk=item).quantity == 10


# trace: FR-023, FR-024, FR-026, AC-UC-004-015, AC-UC-004-016, ADDR-008
def test_delete_items_recalculates_and_keeps_coupon_with_zero_amounts_when_cart_empties(shop):
    client = h.api(h.BUYER_A)
    h.add_item(client, "CLO-002-WH", 2)
    applied = client.post("/api/cart/coupon", {"coupon_code": "SPRING10"}, format="json").json()
    assert _amounts(applied) == {"subtotal": 800, "discount_amount": 80, "discounted_subtotal": 720,
                                 "shipping_fee": 500, "tax_amount": 122, "total_amount": 1342}
    h.add_item(client, "MUG-001-BL", 1)
    removed = client.delete(f"/api/cart/items/{_item_id(client.get('/api/cart').json(), 'MUG-001-BL')}")
    assert removed.status_code == 200 and [row["sku"] for row in removed.json()["items"]] == ["CLO-002-WH"]
    assert _amounts(removed.json())["total_amount"] == 1342
    emptied = client.delete(f"/api/cart/items/{_item_id(removed.json(), 'CLO-002-WH')}")
    assert emptied.status_code == 200
    assert emptied.json()["items"] == [] and emptied.json()["total_quantity"] == 0
    assert emptied.json()["coupon"]["code"] == "SPRING10"
    assert emptied.json()["coupon"]["applicable"] is False
    assert emptied.json()["coupon"]["inapplicable_reason"] == "cart_empty"
    assert _amounts(emptied.json()) == ZERO
    assert client.get("/api/cart").json()["coupon"]["code"] == "SPRING10"
    assert (h.sku("CLO-002-WH").stock_quantity, h.sku("MUG-001-BL").stock_quantity) == (20, 20)


# trace: FR-024, FR-025, AC-UC-005-005, AC-UC-005-008, AC-UC-005-009, AC-UC-005-010, AC-UC-005-011, AC-UC-005-012, AC-UC-005-014, AC-UC-005-015, AC-UC-005-016, AC-UC-005-017, AC-UC-005-018, AC-UC-005-019, ADDR-008, ADDR-006
def test_coupon_apply_and_remove_follow_validity_minimum_and_single_coupon_rules(shop):
    client = h.api(h.BUYER_A)
    empty = client.post("/api/cart/coupon", {"coupon_code": "SPRING10"}, format="json")
    assert empty.status_code == 409 and h.error_code(empty) == "CART_EMPTY"
    assert h.error_code(client.post("/api/cart/coupon", {"coupon_code": "ABC_1"}, format="json")) == \
        "VALIDATION_ERROR"
    h.add_item(client, "BWL-007-WH", 1)
    h.add_item(client, "TRV-009-NA", 1)
    assert h.error_code(client.post("/api/cart/coupon", {"coupon_code": "A" * 21}, format="json")) == \
        "VALIDATION_ERROR"
    assert h.error_code(client.post("/api/cart/coupon", {"coupon_code": "NOPE"}, format="json")) == \
        "COUPON_NOT_FOUND"
    future = client.post("/api/cart/coupon", {"coupon_code": "FUTURE"}, format="json")
    assert h.error_code(future) == "COUPON_NOT_YET_VALID"
    assert set(future.json()["error"]["context"]) == {"valid_from", "valid_to"}
    short = client.post("/api/cart/coupon", {"coupon_code": "MIN3000"}, format="json")
    assert h.error_code(short) == "MINIMUM_PURCHASE_NOT_MET"
    assert short.json()["error"]["context"] == {"min_purchase_amount": 3000, "subtotal": 2999}
    shop.set_now(h.BASE_TIME + timedelta(minutes=30, seconds=1))
    assert h.error_code(client.post("/api/cart/coupon", {"coupon_code": "ENDSOON"}, format="json")) == \
        "COUPON_EXPIRED"
    shop.set_now(h.BASE_TIME + timedelta(minutes=30, microseconds=999999))
    at_end = client.post("/api/cart/coupon", {"coupon_code": " endsoon "}, format="json")
    assert at_end.status_code == 200 and at_end.json()["coupon"]["code"] == "ENDSOON"
    assert at_end.json()["coupon"]["applicable"] is True and at_end.json()["discount_amount"] == 449
    again = client.post("/api/cart/coupon", {"coupon_code": "FIX1000"}, format="json")
    assert h.error_code(again) == "COUPON_ALREADY_APPLIED"
    assert again.json()["error"]["context"] == {"applied_coupon_code": "ENDSOON"}
    assert h.error_code(client.post("/api/cart/coupon", {"coupon_code": "ENDSOON"}, format="json")) == \
        "COUPON_ALREADY_APPLIED"
    removed = client.delete("/api/cart/coupon")
    assert removed.status_code == 200 and removed.json()["coupon"] is None and removed.json()["discount_amount"] == 0
    assert client.delete("/api/cart/coupon").status_code == 200
    shop.set_now(h.BASE_TIME)
    h.add_item(client, "CLO-002-WH", 1)
    reached = client.post("/api/cart/coupon", {"coupon_code": "MIN3000"}, format="json")
    assert reached.status_code == 200 and reached.json()["discount_amount"] == 500
    other = h.api(h.BUYER_B)
    h.add_item(other, "SET-011-A", 1)
    equal = other.post("/api/cart/coupon", {"coupon_code": "min3000"}, format="json")
    assert equal.status_code == 200 and equal.json()["subtotal"] == 3000 and equal.json()["discount_amount"] == 500


# trace: FR-025, FR-026, AC-UC-005-018, AC-UC-005-019, ADDR-008
def test_coupon_removal_recalculates_all_amounts_and_removal_without_coupon_changes_nothing(shop):
    """IT-GF-051（AC-UC-005-018・019）：解除で割引0円・送料を含む全金額を再計算し、明細・在庫は不変。未適用の解除は変化なし。"""
    buyer = h.api(h.BUYER_A)
    assert h.add_item(buyer, "POT-005-S", 3).status_code == 200
    applied = buyer.post("/api/cart/coupon", {"coupon_code": "SPRING10"}, format="json")
    assert applied.status_code == 200 and applied.json()["coupon"]["code"] == "SPRING10"
    assert tuple(_amounts(applied.json()).values()) == (5550, 555, 4995, 500, 549, 6044)
    removed = buyer.delete("/api/cart/coupon")
    assert removed.status_code == 200
    assert removed.json()["coupon"] is None
    assert tuple(_amounts(removed.json()).values()) == (5550, 0, 5550, 0, 555, 6105)
    assert [(row["sku"], row["quantity"]) for row in removed.json()["items"]] == [("POT-005-S", 3)]
    inquiry = buyer.get("/api/cart").json()
    assert inquiry["coupon"] is None and tuple(_amounts(inquiry).values()) == (5550, 0, 5550, 0, 555, 6105)
    assert [(row["sku"], row["quantity"]) for row in inquiry["items"]] == [("POT-005-S", 3)]
    assert Cart.objects.get(user_id=h.user_id(h.BUYER_A), status="active").coupon_id is None
    assert h.sku("POT-005-S").stock_quantity == 20

    other = h.api(h.BUYER_B)
    assert h.add_item(other, "CLO-002-WH", 2).status_code == 200
    before = other.get("/api/cart").json()
    assert before["coupon"] is None
    without_coupon = other.delete("/api/cart/coupon")
    assert without_coupon.status_code == 200
    assert without_coupon.json()["coupon"] is None
    assert [(row["sku"], row["quantity"]) for row in without_coupon.json()["items"]] == [("CLO-002-WH", 2)]
    assert tuple(_amounts(without_coupon.json()).values()) == (800, 0, 800, 500, 130, 1430)
    assert other.get("/api/cart").json() == before
    assert h.sku("CLO-002-WH").stock_quantity == 20


# trace: FR-026, FR-030, AC-UC-004-017, AC-UC-005-001, AC-UC-005-002, AC-UC-005-003, AC-UC-005-004, AC-UC-005-020, AC-UC-005-021, AC-UC-005-022, ADDR-006
def test_amount_breakdown_matches_requirement_examples_and_is_fixed_on_order(shop):
    cases = [
        ([("BRD-003-L", 1)], None, (4999, 0, 4999, 500, 549, 6048)),
        ([("POT-005-S", 3)], "SPRING10", (5550, 555, 4995, 500, 549, 6044)),
        ([("SET-011-A", 2)], "FIX1000", (6000, 1000, 5000, 0, 500, 5500)),
        ([("CLO-002-WH", 2)], "FIX1000", (800, 800, 0, 500, 50, 550)),
        ([("BWL-007-WH", 1)], "OFF15", (1999, 299, 1700, 500, 220, 2420)),
    ]
    for index, (lines, coupon, expected) in enumerate(cases):
        email = f"amount{index}@example.com"
        h.api().post("/api/auth/register", {"email": email, "password": "Amount2027x",
                                            "password_confirmation": "Amount2027x", "name": "金額 確認"},
                     format="json")
        client = h.api(email, "Amount2027x")
        for code, quantity in lines:
            h.add_item(client, code, quantity)
        if coupon:
            client.post("/api/cart/coupon", {"coupon_code": coupon}, format="json")
        cart = client.get("/api/cart").json()
        assert tuple(_amounts(cart).values()) == expected, (lines, coupon)
        order = h.place_order(client)
        assert order.status_code == 201
        assert tuple(_amounts(order.json()).values()) == expected
        if coupon:
            assert order.json()["coupon"]["code"] == coupon
    client = h.api(h.BUYER_A)
    h.add_item(client, "CLO-002-WH", 8)
    client.post("/api/cart/coupon", {"coupon_code": "MIN3000"}, format="json")
    item = _item_id(client.get("/api/cart").json(), "CLO-002-WH")
    lowered = client.patch(f"/api/cart/items/{item}", {"quantity": 7}, format="json").json()
    assert lowered["coupon"]["applicable"] is False
    assert lowered["coupon"]["inapplicable_reason"] == "minimum_purchase_not_met" and lowered["discount_amount"] == 0
    raised = client.patch(f"/api/cart/items/{item}", {"quantity": 8}, format="json").json()
    assert raised["coupon"]["applicable"] is True and raised["discount_amount"] == 500
    other = h.api(h.BUYER_B)
    h.add_item(other, "POT-005-S", 3)
    assert other.post("/api/cart/coupon", {"coupon_code": "OFF15"}, format="json").status_code == 200
    shop.set_now(h.BASE_TIME.replace(month=5, day=1, hour=0))
    expired = h.api(h.BUYER_B).get("/api/cart").json()
    assert expired["coupon"]["code"] == "OFF15" and expired["coupon"]["inapplicable_reason"] == "expired"
    assert tuple(_amounts(expired).values()) == (5550, 0, 5550, 0, 555, 6105)


# trace: FR-021, AC-UC-004-025, ADDR-003
@pytest.mark.django_db(transaction=True)
def test_simultaneous_additions_of_same_sku_never_exceed_ten(tmp_path, test_support):
    test_support.set_now(h.BASE_TIME)
    ok, _, err = h.load(tmp_path)
    assert ok, err
    owner = h.api(h.BUYER_A)
    for trial in range(10):
        clients = [h.api(h.BUYER_A), h.api(h.BUYER_A)]
        results, spread = h.run_simultaneously([lambda c=c: h.add_item(c, "MUG-001-BL", 6) for c in clients])
        assert spread <= 0.01, f"送信開始時刻の差 {spread:.4f}s"
        statuses = sorted(response.status_code for response in results)
        assert statuses == [200, 409], (trial, statuses)
        assert h.error_code(next(r for r in results if r.status_code == 409)) == "QUANTITY_LIMIT_EXCEEDED"
        cart = owner.get("/api/cart").json()
        assert [(row["sku"], row["quantity"]) for row in cart["items"]] == [("MUG-001-BL", 6)]
        assert h.sku("MUG-001-BL").stock_quantity == 20
        assert owner.delete(f"/api/cart/items/{cart['items'][0]['cart_item_id']}").status_code == 200
