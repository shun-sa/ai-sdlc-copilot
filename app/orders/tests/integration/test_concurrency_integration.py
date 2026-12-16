# trace: FR-030, FR-031, FR-034, FR-043, FR-045, NFR-PF-07, AC-UC-006-019, AC-UC-006-020, AC-UC-006-021, AC-UC-007-013, AC-UC-007-019, AC-UC-009-007, AC-UC-011-020, AC-UC-012-009, AC-UC-012-010, AC-UC-012-011, ADDR-003, ADDR-004, ADDR-006
"""同時実行・二重送信の結合試験（同一プロセスの複数スレッドから Web API を同時に要求 → orders・cart・payments → DB の行ロック）。

期待値は FR-030・FR-031・FR-034・FR-043・FR-045・NFR-PF-07 と、ADDR-003 が参照する同時実行の AC（10試行）から導出する。
同時実行の結果は逐次実行したいずれかの順序の結果と一致すること（受領指定 2.2.1）を各試行の後のデータで確認する。
"""
import pytest

from common.tests.integration import _helpers as h
from orders.models import Order, OrderItem, OrderStatusHistory, PaymentRecord

pytestmark = pytest.mark.django_db(transaction=True)

TRIALS = 10
BUYERS = [f"buyer{number:02d}@example.com" for number in range(1, 11)]
EXTRA_USERS = [{"email": email, "password": f"Buyer{index:02d}-Pass", "name": f"同時 購入者{index:02d}",
                "role": "buyer"} for index, email in enumerate(BUYERS, 1)]
PASSWORDS = {email: f"Buyer{index:02d}-Pass" for index, email in enumerate(BUYERS, 1)}


# trace: FR-030, ADDR-006
@pytest.fixture
def world(tmp_path, test_support):
    test_support.set_now(h.BASE_TIME)
    ok, _, err = h.load(tmp_path, h.definition(extra_users=EXTRA_USERS))
    assert ok, err
    return test_support


# trace: FR-030
def _set_stock(code, quantity):
    target = h.sku(code)
    target.stock_quantity = quantity
    target.save()


# trace: FR-030
def _ensure_line(client, code, quantity=1):
    cart = client.get("/api/cart").json()
    if not cart["items"]:
        assert h.add_item(client, code, quantity).status_code == 200


# trace: FR-030, AC-UC-006-019, ADDR-003
def test_two_buyers_confirming_last_unit_simultaneously_one_succeeds(world):
    buyers = [h.api(h.BUYER_A), h.api(h.BUYER_B)]
    for trial in range(TRIALS):
        _set_stock("TRV-009-NA", 1)
        for client in buyers:
            _ensure_line(client, "TRV-009-NA")
        orders_before, history_before = Order.objects.count(), OrderStatusHistory.objects.count()
        results, spread = h.run_simultaneously([lambda c=c: h.place_order(c) for c in buyers])
        assert spread <= 0.01, f"送信開始時刻の差 {spread:.4f}s"
        assert sorted(response.status_code for response in results) == [201, 409], trial
        failed = next(response for response in results if response.status_code == 409)
        assert h.error_code(failed) == "INSUFFICIENT_STOCK"
        assert failed.json()["error"]["context"]["items"] == [{"sku_id": h.sku("TRV-009-NA").pk, "sku": "TRV-009-NA",
                                                               "requested_quantity": 1, "stock_quantity": 0}]
        assert h.sku("TRV-009-NA").stock_quantity == 0
        assert (Order.objects.count(), OrderStatusHistory.objects.count()) == (orders_before + 1, history_before + 1)
        loser = buyers[results.index(failed)]
        assert [(row["sku"], row["quantity"]) for row in loser.get("/api/cart").json()["items"]] == [("TRV-009-NA", 1)]


# trace: NFR-PF-07, FR-030, AC-UC-006-020, ADDR-003
def test_ten_parallel_order_confirmations_never_allocate_beyond_stock_in_ten_rounds(world):
    buyers = [h.api(email, PASSWORDS[email]) for email in BUYERS]
    for trial in range(TRIALS):
        _set_stock("TRV-009-NA", 3)
        for client in buyers:
            _ensure_line(client, "TRV-009-NA")
        existing = set(Order.objects.values_list("pk", flat=True))
        results, spread = h.run_simultaneously([lambda c=c: h.place_order(c) for c in buyers])
        assert spread <= 0.01, f"送信開始時刻の差 {spread:.4f}s"
        statuses = [response.status_code for response in results]
        assert statuses.count(201) == 3 and statuses.count(409) == 7, (trial, statuses)
        assert all(h.error_code(response) == "INSUFFICIENT_STOCK" for response in results
                   if response.status_code == 409)
        assert h.sku("TRV-009-NA").stock_quantity == 0
        new_orders = Order.objects.exclude(pk__in=existing)
        assert new_orders.count() == 3
        assert sum(OrderItem.objects.filter(order__in=new_orders).values_list("quantity", flat=True)) == 3
        for client, response in zip(buyers, results):
            if response.status_code == 409:
                assert len(client.get("/api/cart").json()["items"]) == 1


# trace: NFR-PF-07, FR-030, ADDR-003, ADDR-006
def test_vdc05_ten_parallel_order_confirmations_with_stock_five_reset_each_trial(tmp_path, test_support):
    """IT-GF-052（NFR-PF-07・VDC-05）：在庫数量5の在庫単位1件を1個ずつカートに入れた購入者10人が同時に注文確定（10並列×10回）。

    試行ごとに既存データ（監査ログを除く）を削除してから投入する指定の初期データ一括投入で VDC-05 に初期化し、
    カート明細はカート明細追加の操作で作る。各回：成功5件・在庫不足5件、在庫0（0未満にならない）、引当合計5（初期の在庫数量以下）。
    """
    test_support.set_now(h.BASE_TIME)
    accounts = [{"email": f"vdc05-buyer{index:02d}@example.com", "password": f"Vdc05Buyer{index:02d}x",
                 "name": f"同時 検証{index:02d}", "role": "buyer"} for index in range(1, 11)]
    data = {
        "users": accounts,
        "suppliers": [{"code": "SUP-VDC", "name": "架空同時検証 株式会社"}],
        "categories": [{"code": "vdc", "name": "同時検証", "display_order": 10}],
        "products": [{"code": "VDC-005", "name": "同時検証の商品", "description": "", "category_codes": ["vdc"],
                      "registered_at": "2027-03-01T10:00:00+09:00"}],
        "skus": [{"sku": "VDC-005-A", "product_code": "VDC-005", "supplier_code": "SUP-VDC", "spec_name": "標準",
                  "price": 1000, "stock_quantity": 5}],
        "coupons": [],
    }
    for trial in range(TRIALS):
        ok, _, err = h.load(tmp_path, data, reset=True, name=f"vdc05-{trial:02d}.json")
        assert ok, (trial, err)
        assert (Order.objects.count(), h.sku("VDC-005-A").stock_quantity) == (0, 5), trial
        buyers = [h.api(account["email"], account["password"]) for account in accounts]
        for client in buyers:
            assert h.add_item(client, "VDC-005-A", 1).status_code == 200
        results, spread = h.run_simultaneously([lambda c=c: h.place_order(c) for c in buyers])
        assert spread <= 0.01, f"送信開始時刻の差 {spread:.4f}s"
        statuses = [response.status_code for response in results]
        assert statuses.count(201) == 5 and statuses.count(409) == 5, (trial, statuses)
        for response in results:
            if response.status_code == 409:
                assert h.error_code(response) == "INSUFFICIENT_STOCK", trial
                assert response.json()["error"]["context"]["items"] == [{
                    "sku_id": h.sku("VDC-005-A").pk, "sku": "VDC-005-A", "requested_quantity": 1,
                    "stock_quantity": 0}], trial
        stock = h.sku("VDC-005-A").stock_quantity
        assert stock == 0, (trial, stock)
        assert Order.objects.count() == 5, trial
        allocated = sum(OrderItem.objects.values_list("quantity", flat=True))
        assert allocated == 5 and allocated <= 5, (trial, allocated)
        for client, response in zip(buyers, results):
            items = client.get("/api/cart").json()["items"]
            if response.status_code == 409:
                assert [(row["sku"], row["quantity"]) for row in items] == [("VDC-005-A", 1)], trial
            else:
                assert items == [], trial


# trace: FR-030, AC-UC-006-021, ADDR-003
def test_double_submission_of_same_cart_creates_one_order(world):
    login = h.api(h.BUYER_A)
    twins = [h.api(), h.api()]
    for twin in twins:
        twin.credentials(HTTP_AUTHORIZATION="Bearer " + login.token)
    for trial in range(TRIALS):
        _set_stock("MUG-001-BL", 10)
        _ensure_line(login, "MUG-001-BL")
        orders_before, history_before = Order.objects.count(), OrderStatusHistory.objects.count()
        results, spread = h.run_simultaneously([lambda c=c: h.place_order(c) for c in twins])
        assert spread <= 0.01, f"送信開始時刻の差 {spread:.4f}s"
        assert sorted(response.status_code for response in results) == [201, 409], trial
        assert h.error_code(next(r for r in results if r.status_code == 409)) == "CART_EMPTY"
        assert h.error_code(h.place_order(login)) == "CART_EMPTY"
        assert (Order.objects.count(), OrderStatusHistory.objects.count()) == (orders_before + 1, history_before + 1)
        assert h.sku("MUG-001-BL").stock_quantity == 9


# trace: FR-031, AC-UC-007-013, ADDR-004
def test_simultaneous_payments_register_one_approval(world):
    buyer = h.api(h.BUYER_A)
    other_session = h.api(h.BUYER_A)
    for trial in range(TRIALS):
        order = h.buy(buyer, ("MUG-001-WH", 2))
        stock = h.sku("MUG-001-WH").stock_quantity
        results, spread = h.run_simultaneously([lambda: h.pay(buyer, order["order_id"]),
                                                lambda: h.pay(other_session, order["order_id"])])
        assert spread <= 0.01, f"送信開始時刻の差 {spread:.4f}s"
        assert sorted(response.status_code for response in results) == [200, 409], trial
        refused = next(response for response in results if response.status_code == 409)
        assert h.error_code(refused) == "INVALID_ORDER_STATUS"
        assert refused.json()["error"]["context"] == {"current_status": "paid"}
        assert list(PaymentRecord.objects.filter(order_id=order["order_id"]).values_list("result", flat=True)) == [
            "approved"]
        assert list(OrderStatusHistory.objects.filter(order_id=order["order_id"]).order_by("pk").values_list(
            "from_status", "to_status")) == [(None, "created"), ("created", "paid")]
        assert Order.objects.get(pk=order["order_id"]).paid_at is not None
        assert h.sku("MUG-001-WH").stock_quantity == stock
        if h.sku("MUG-001-WH").stock_quantity < 2:
            _set_stock("MUG-001-WH", 30)


# trace: FR-031, FR-034, AC-UC-007-019, ADDR-004, ADDR-003
def test_simultaneous_payment_and_cancel_match_a_sequential_order(world):
    buyer, second = h.api(h.BUYER_A), h.api(h.BUYER_A)
    outcomes = []
    for trial in range(TRIALS):
        order = h.buy(buyer, ("MUG-001-WH", 2))
        stock = h.sku("MUG-001-WH").stock_quantity
        results, spread = h.run_simultaneously([lambda: h.pay(buyer, order["order_id"]),
                                                lambda: second.post(f"/api/orders/{order['order_id']}/cancel")])
        assert spread <= 0.01, f"送信開始時刻の差 {spread:.4f}s"
        payment, cancel = results
        assert cancel.status_code == 200, trial
        records = list(PaymentRecord.objects.filter(order_id=order["order_id"]).values_list("result", flat=True))
        history = list(OrderStatusHistory.objects.filter(order_id=order["order_id"]).order_by("pk").values_list(
            "from_status", "to_status"))
        requests = [r for r in world.payment_requests() if r.order_number == order["order_number"]]
        if payment.status_code == 409:
            assert h.error_code(payment) == "INVALID_ORDER_STATUS"
            assert payment.json()["error"]["context"] == {"current_status": "cancelled"}
            assert records == [] and requests == []
            assert history == [(None, "created"), ("created", "cancelled")]
            outcomes.append("a")
        else:
            assert payment.status_code == 200
            assert records == ["approved"] and len(requests) == 1
            assert history == [(None, "created"), ("created", "paid"), ("paid", "cancelled")]
            outcomes.append("b")
        assert Order.objects.get(pk=order["order_id"]).status == "cancelled"
        assert h.sku("MUG-001-WH").stock_quantity == stock + 2
    assert len(outcomes) == TRIALS


# trace: FR-034, AC-UC-009-007, ADDR-003
def test_simultaneous_buyer_cancellations_return_stock_once(world):
    buyer, second = h.api(h.BUYER_A), h.api(h.BUYER_A)
    for trial in range(TRIALS):
        order = h.buy(buyer, ("MUG-001-WH", 2), ("PLATE-BLU-02", 3))
        stock = (h.sku("MUG-001-WH").stock_quantity, h.sku("PLATE-BLU-02").stock_quantity)
        results, spread = h.run_simultaneously([lambda c=c: c.post(f"/api/orders/{order['order_id']}/cancel")
                                                for c in (buyer, second)])
        assert spread <= 0.01, f"送信開始時刻の差 {spread:.4f}s"
        assert sorted(response.status_code for response in results) == [200, 409], trial
        refused = next(response for response in results if response.status_code == 409)
        assert refused.json()["error"] == {**refused.json()["error"], "code": "INVALID_ORDER_STATUS",
                                           "context": {"current_status": "cancelled"}}
        assert (h.sku("MUG-001-WH").stock_quantity, h.sku("PLATE-BLU-02").stock_quantity) == (stock[0] + 2,
                                                                                               stock[1] + 3)
        assert OrderStatusHistory.objects.filter(order_id=order["order_id"], to_status="cancelled").count() == 1
        assert OrderStatusHistory.objects.filter(order_id=order["order_id"]).count() == 2


# trace: FR-043, AC-UC-011-020, ADDR-003
def test_simultaneous_shipments_by_two_admins_register_one(world):
    buyer = h.api(h.BUYER_B)
    admins = {"TRK-X": h.api(h.ADMIN_X), "TRK-Y": h.api(h.ADMIN_Y)}
    actors = {"TRK-X": h.user_id(h.ADMIN_X), "TRK-Y": h.user_id(h.ADMIN_Y)}
    for trial in range(TRIALS):
        order = h.buy(buyer, ("MUG-001-BL", 1))
        assert h.pay(buyer, order["order_id"]).status_code == 200
        stock = h.sku("MUG-001-BL").stock_quantity
        keys = list(admins)
        results, spread = h.run_simultaneously([
            lambda k=k: admins[k].post(f"/api/admin/orders/{order['order_id']}/ship", {"tracking_number": k},
                                       format="json") for k in keys])
        assert spread <= 0.01, f"送信開始時刻の差 {spread:.4f}s"
        assert sorted(response.status_code for response in results) == [200, 409], trial
        winner = keys[[response.status_code for response in results].index(200)]
        refused = next(response for response in results if response.status_code == 409)
        assert h.error_code(refused) == "INVALID_ORDER_STATUS"
        assert refused.json()["error"]["context"] == {"current_status": "shipped"}
        shipped = OrderStatusHistory.objects.filter(order_id=order["order_id"], to_status="shipped")
        assert shipped.count() == 1 and shipped.get().actor_user_id == actors[winner]
        assert OrderStatusHistory.objects.filter(order_id=order["order_id"]).count() == 3
        assert Order.objects.get(pk=order["order_id"]).tracking_number == winner
        assert h.sku("MUG-001-BL").stock_quantity == stock
        if stock < 2:
            _set_stock("MUG-001-BL", 20)


# trace: FR-045, FR-034, AC-UC-012-009, ADDR-003
def test_simultaneous_admin_and_buyer_cancellations_return_stock_once(world):
    buyer, admin = h.api(h.BUYER_A), h.api(h.ADMIN_X)
    for trial in range(TRIALS):
        order = h.buy(buyer, ("MUG-001-WH", 2))
        stock = h.sku("MUG-001-WH").stock_quantity
        results, spread = h.run_simultaneously([
            lambda: admin.post(f"/api/admin/orders/{order['order_id']}/cancel"),
            lambda: buyer.post(f"/api/orders/{order['order_id']}/cancel")])
        assert spread <= 0.01, f"送信開始時刻の差 {spread:.4f}s"
        assert sorted(response.status_code for response in results) == [200, 409], trial
        refused = next(response for response in results if response.status_code == 409)
        assert h.error_code(refused) == "INVALID_ORDER_STATUS"
        assert refused.json()["error"]["context"] == {"current_status": "cancelled"}
        winner_role = "admin" if results[0].status_code == 200 else "buyer"
        cancelled = OrderStatusHistory.objects.filter(order_id=order["order_id"], to_status="cancelled")
        assert cancelled.count() == 1 and cancelled.get().actor_role == winner_role
        assert h.sku("MUG-001-WH").stock_quantity == stock + 2


# trace: FR-045, FR-043, AC-UC-012-010, ADDR-003
def test_simultaneous_admin_cancel_and_shipment_only_one_succeeds(world):
    buyer, admin_x, admin_y = h.api(h.BUYER_B), h.api(h.ADMIN_X), h.api(h.ADMIN_Y)
    for trial in range(TRIALS):
        _set_stock("PLATE-BLU-02", 12)
        order = h.buy(buyer, ("PLATE-BLU-02", 3))
        assert h.pay(buyer, order["order_id"]).status_code == 200
        stock = h.sku("PLATE-BLU-02").stock_quantity
        history = OrderStatusHistory.objects.filter(order_id=order["order_id"]).count()
        results, spread = h.run_simultaneously([
            lambda: admin_x.post(f"/api/admin/orders/{order['order_id']}/cancel"),
            lambda: admin_y.post(f"/api/admin/orders/{order['order_id']}/ship", {"tracking_number": "TRK-Y"},
                                 format="json")])
        assert spread <= 0.01, f"送信開始時刻の差 {spread:.4f}s"
        cancel, ship = results
        assert sorted([cancel.status_code, ship.status_code]) == [200, 409], trial
        saved = Order.objects.get(pk=order["order_id"])
        if cancel.status_code == 200:
            assert ship.json()["error"]["context"] == {"current_status": "cancelled"}
            assert (saved.status, saved.shipped_at, saved.tracking_number) == ("cancelled", None, None)
            assert h.sku("PLATE-BLU-02").stock_quantity == stock + 3
        else:
            assert cancel.json()["error"]["context"] == {"current_status": "shipped"}
            assert (saved.status, saved.tracking_number, saved.cancelled_at) == ("shipped", "TRK-Y", None)
            assert h.sku("PLATE-BLU-02").stock_quantity == stock
        assert OrderStatusHistory.objects.filter(order_id=order["order_id"]).count() == history + 1
        assert list(PaymentRecord.objects.filter(order_id=order["order_id"]).values_list("result", flat=True)) == [
            "approved"]


# trace: FR-045, FR-031, AC-UC-012-011, ADDR-004, ADDR-003
def test_simultaneous_admin_cancel_and_buyer_payment_match_a_sequential_order(world):
    buyer, admin = h.api(h.BUYER_A), h.api(h.ADMIN_X)
    for trial in range(TRIALS):
        order = h.buy(buyer, ("MUG-001-WH", 2))
        assert order["total_amount"] == 5500
        stock = h.sku("MUG-001-WH").stock_quantity
        results, spread = h.run_simultaneously([
            lambda: admin.post(f"/api/admin/orders/{order['order_id']}/cancel"),
            lambda: h.pay(buyer, order["order_id"])])
        assert spread <= 0.01, f"送信開始時刻の差 {spread:.4f}s"
        cancel, payment = results
        assert cancel.status_code == 200, trial
        detail = admin.get(f"/api/admin/orders/{order['order_id']}").json()
        roles = [(row["from_status"], row["to_status"], row["actor_role"]) for row in detail["status_history"]]
        if payment.status_code == 409:
            assert payment.json()["error"]["context"] == {"current_status": "cancelled"}
            assert detail["payments"] == [] and detail["paid_at"] is None
            assert roles == [(None, "created", "buyer"), ("created", "cancelled", "admin")]
        else:
            assert payment.status_code == 200
            assert [(row["result"], row["amount"]) for row in detail["payments"]] == [("approved", 5500)]
            assert detail["paid_at"] is not None
            assert roles == [(None, "created", "buyer"), ("created", "paid", "buyer"), ("paid", "cancelled", "admin")]
        assert detail["status"] == "cancelled"
        assert (detail["can_ship"], detail["can_deliver"], detail["can_cancel"]) == (False, False, False)
        assert h.sku("MUG-001-WH").stock_quantity == stock + 2
