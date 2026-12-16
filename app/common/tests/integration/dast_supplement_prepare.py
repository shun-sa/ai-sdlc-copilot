# trace: NFR-SC-29, NFR-SC-21, ADDR-001, ADDR-002, ADDR-008
"""脆弱性診断（NFR-SC-29）の補足の準備。結合試験 Runner の実検査コマンドとして、IT-122 の後に実行する。

python common/tests/integration/dast_supplement_prepare.py api|screens

- api（IT-GF-054）：IT-122 の Web API の診断は、診断中のログイン状態とカートを保つため、状態を終わらせる2操作
  （DELETE /api/cart/items/{cart_item_id}：FR-023、POST /api/auth/logout：FR-003）を定義に含めない。この2操作を、
  診断専用の別のログイン状態（購入者で新たにログインした2つのログイン状態。複数のログイン状態は独立：NFR-SC-18）で
  1操作ずつ診断できるよう、Web API の定義と要求ヘッダーの置換設定を書き出す。IT-122 の定義と合わせて ADDR-008 の全操作になる。
- screens（IT-GF-055）：全画面（SCR-001〜SCR-010、SCR-101〜SCR-103、SCR-901）の URL を一覧にした定義を、購入者・管理者の
  画面のログイン状態で書き出す（画面の巡回（spider）で到達できない画面がないよう URL を明示して診断する）。
書き出す先は reports/integration-test/dast/（ログイン状態の値は zap-supp-*.prop だけに書き、判定の後に削除する）。
"""
import json
import os
import sys

import dast_prepare as base

OUT = base.OUT
TARGET = base.TARGET
SCREEN_PATHS_BUYER = {
    "SCR-001": "/", "SCR-002": "/products/{product_id}", "SCR-003": "/register", "SCR-004": "/login",
    "SCR-005": "/cart", "SCR-006": "/checkout", "SCR-007": "/orders/{order_id}/complete",
    "SCR-008": "/orders/{order_id}/payment", "SCR-009": "/orders", "SCR-010": "/orders/{order_id}",
    "SCR-901（対象なし）": "/products/{missing_product_id}", "SCR-901（権限なし）": "/admin/orders",
}
SCREEN_PATHS_ADMIN = {
    "SCR-101": "/admin/skus", "SCR-102": "/admin/orders", "SCR-103": "/admin/orders/{order_id}",
    "SCR-001": "/", "SCR-002": "/products/{product_id}", "SCR-003": "/register", "SCR-004": "/login",
    "SCR-901（対象なし）": "/admin/orders/{missing_order_id}", "SCR-901（権限なし）": "/cart",
}


# trace: NFR-SC-29, ADDR-001
def _prop(rules, exclude_logout):
    lines = []
    for index, (name, header, value) in enumerate(rules):
        prefix = f"replacer.full_list({index})"
        lines += [f"{prefix}.description={name}", f"{prefix}.enabled=true", f"{prefix}.matchtype=REQ_HEADER",
                  f"{prefix}.matchstr={header}", f"{prefix}.regex=false", f"{prefix}.replacement={value}"]
    if exclude_logout:
        lines += ["globalexcludeurl.url_list.url(0).regex=.*/logout.*", "globalexcludeurl.url_list.url(0).enabled=true",
                  "globalexcludeurl.url_list.url(0).description=logout"]
    return "\n".join(lines) + "\n"


# trace: NFR-SC-29, ADDR-008
def _definition(title, paths):
    return {"openapi": "3.0.3", "info": {"title": title, "version": "1"}, "servers": [{"url": TARGET}],
            "paths": paths}


# trace: NFR-SC-29, ADDR-008
def _operation(method, parameters=()):
    return {method: {"responses": {"200": {"description": "ok"}},
                     "parameters": [{"name": name, "in": "path", "required": True, "schema": {"type": "integer"},
                                     "example": example} for name, example in parameters]}}


# trace: NFR-SC-29, ADDR-008
def _in_stock_sku(url, token):
    products = [row for row in base._call(url, token, "GET", "/api/products")["results"] if row["in_stock"]]
    detail = base._call(url, token, "GET", f"/api/products/{products[0]['product_id']}")
    return products[0]["product_id"], next(row["sku_id"] for row in detail["skus"] if row["in_stock"])


# trace: NFR-SC-29, ADDR-008
def prepare_api(url):
    buyer = base._account("buyer")
    delete_token, logout_token = base.api_token(url, buyer), base.api_token(url, buyer)
    _, sku = _in_stock_sku(url, delete_token)
    cart = base._call(url, delete_token, "POST", "/api/cart/items", {"sku_id": sku, "quantity": 1})
    item = cart["items"][0]["cart_item_id"]
    definitions = {
        "openapi-supp-cart-delete.json": _definition("MiniCommerce Web API（購入者・明細削除）", {
            "/api/cart/items/{cart_item_id}": _operation("delete", [("cart_item_id", item)])}),
        "openapi-supp-logout.json": _definition("MiniCommerce Web API（購入者・ログアウト）", {
            "/api/auth/logout": _operation("post")}),
    }
    for name, value in definitions.items():
        (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "zap-supp-cart-delete.prop").write_text(_prop([("bearer", "Authorization", "Bearer " + delete_token)],
                                                         exclude_logout=True), encoding="utf-8")
    (OUT / "zap-supp-logout.prop").write_text(_prop([("bearer", "Authorization", "Bearer " + logout_token)],
                                                    exclude_logout=False), encoding="utf-8")
    return {"definitions": sorted(definitions), "operations": ["DELETE /api/cart/items/{cart_item_id}",
                                                               "POST /api/auth/logout"],
            "sessions": "購入者で診断専用に新たにログインした2つのログイン状態（明細削除用・ログアウト用。値は記録しない）"}


# trace: NFR-SC-29, ADDR-002
def prepare_screens(url):
    buyer, admin = base._account("buyer"), base._account("admin")
    token = base.api_token(url, buyer)
    product, sku = _in_stock_sku(url, token)
    base._call(url, token, "POST", "/api/cart/items", {"sku_id": sku, "quantity": 1})
    order = base._call(url, token, "POST", "/api/orders", {"recipient_name": "診断 太郎", "postal_code": "1000001",
                                                          "prefecture": "13", "address1": "診断区1-2-3",
                                                          "phone_number": "0312345678"})
    base._call(url, token, "POST", "/api/cart/items", {"sku_id": sku, "quantity": 1})
    ids = {"product_id": product, "order_id": order["order_id"], "missing_product_id": 999999999,
           "missing_order_id": 999999999}
    written = []
    for role, account, screens in (("buyer", buyer, SCREEN_PATHS_BUYER), ("admin", admin, SCREEN_PATHS_ADMIN)):
        paths = {}
        for template in screens.values():
            concrete = template
            for key, value in ids.items():
                concrete = concrete.replace("{" + key + "}", str(value))
            paths[concrete] = _operation("get")
        name = f"openapi-supp-screens-{role}.json"
        (OUT / name).write_text(json.dumps(_definition(f"MiniCommerce 画面（{role}）", paths), ensure_ascii=False,
                                           indent=1), encoding="utf-8")
        cookies = base.screen_session(url, account)
        (OUT / f"zap-supp-screens-{role}.prop").write_text(_prop([("cookie", "Cookie", "; ".join(
            f"{key}={value}" for key, value in cookies.items()))], exclude_logout=True), encoding="utf-8")
        written.append(name)
    return {"definitions": written, "screens": {"buyer": SCREEN_PATHS_BUYER, "admin": SCREEN_PATHS_ADMIN},
            "ids": ids, "sessions": "購入者・管理者の画面のログイン状態（値は記録しない）"}


# trace: NFR-SC-29
def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    url = os.environ.get("MC_STACK_BASE_URL", "")
    if mode not in ("api", "screens"):
        print("[TEST_ERROR] 引数は api または screens")
        return 2
    if not url:
        print("[ENVIRONMENT_ERROR] MC_STACK_BASE_URL が指定されていません")
        return 2
    OUT.mkdir(parents=True, exist_ok=True)
    record = prepare_api(url) if mode == "api" else prepare_screens(url)
    path = OUT / f"supplement-{mode}-prepare.json"
    path.write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"診断の補足（{mode}）の準備が完了しました：{record['definitions']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
