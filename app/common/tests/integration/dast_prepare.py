# trace: NFR-SC-29, NFR-SC-21, ADDR-001, ADDR-008, ADDR-002
"""脆弱性診断（動的診断、NFR-SC-29）の準備。結合試験 Runner の実検査コマンドとして実行する。

ENV-01 の一時スタック（MC_STACK_BASE_URL）に初期データの架空アカウントでログインし、診断ツール（OWASP ZAP）が
全画面・全API をログイン状態で要求できるよう、要求ヘッダーの置換設定と Web API の定義（ADDR-008 の操作）を
reports/integration-test/dast/ に書き出す。状態を終わらせる2操作（ログアウト POST /api/auth/logout、明細削除
DELETE /api/cart/items/{cart_item_id}）は、診断中のログイン状態・カートを失わないよう本定義から除き、診断専用の別のログイン状態で
補足の診断（dast_supplement_prepare.py api・dast_supplement_gate.py api、IT-GF-054）を行う。画面のログアウトも巡回から除く。
"""
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

APP = Path(__file__).resolve().parents[3]
OUT = APP.parent / "reports" / "integration-test" / "dast"
TARGET = "http://app:8000"
SEED = json.loads((APP / "seed" / "initial_data.json").read_text(encoding="utf-8"))


# trace: NFR-SC-29, ADDR-002
def _account(role):
    return next(user for user in SEED["users"] if user["role"] == role)


# trace: NFR-SC-29, ADDR-002
def screen_session(base, account):
    jar = CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    page = opener.open(base + "/login", timeout=30).read().decode("utf-8")
    token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', page).group(1)
    body = urllib.parse.urlencode({"email": account["email"], "password": account["password"], "next": "",
                                   "csrfmiddlewaretoken": token}).encode("utf-8")
    opener.open(urllib.request.Request(base + "/login", data=body, headers={"Origin": base,
                                                                           "Referer": base + "/login"}), timeout=30)
    cookies = {item.name: item.value for item in jar}
    assert "sessionid" in cookies, "画面のログインに失敗"
    return cookies


# trace: NFR-SC-29, ADDR-001
def api_token(base, account):
    request = urllib.request.Request(base + "/api/auth/login", method="POST",
                                     data=json.dumps({"email": account["email"],
                                                      "password": account["password"]}).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(request, timeout=30).read())["token"]


# trace: NFR-SC-29, ADDR-008
def _call(base, token, method, path, body=None):
    request = urllib.request.Request(base + path, method=method,
                                     data=json.dumps(body).encode("utf-8") if body is not None else None,
                                     headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    try:
        return json.loads(urllib.request.urlopen(request, timeout=30).read() or b"{}")
    except urllib.error.HTTPError as error:
        return json.loads(error.read() or b"{}")


# trace: NFR-SC-29
def replacer(cookies, token):
    lines = []
    rules = [("cookie", "Cookie", "; ".join(f"{key}={value}" for key, value in cookies.items())),
             ("bearer", "Authorization", "Bearer " + token)]
    for index, (name, header, value) in enumerate(rules):
        prefix = f"replacer.full_list({index})"
        lines += [f"{prefix}.description={name}", f"{prefix}.enabled=true", f"{prefix}.matchtype=REQ_HEADER",
                  f"{prefix}.matchstr={header}", f"{prefix}.regex=false", f"{prefix}.replacement={value}"]
    lines += ["globalexcludeurl.url_list.url(0).regex=.*/logout.*", "globalexcludeurl.url_list.url(0).enabled=true",
              "globalexcludeurl.url_list.url(0).description=logout",
              "globalexcludeurl.url_list.url(1).regex=.*/api/auth/logout.*",
              "globalexcludeurl.url_list.url(1).enabled=true", "globalexcludeurl.url_list.url(1).description=apilogout"]
    return "\n".join(lines) + "\n"


# trace: NFR-SC-29, ADDR-008
def openapi(role, ids):
    def operation(method, body=None, parameters=()):
        item = {"responses": {"200": {"description": "ok"}},
                "parameters": [{"name": name, "in": place, "required": place == "path", "schema": {"type": kind},
                                "example": example} for name, place, kind, example in parameters]}
        if body is not None:
            item["requestBody"] = {"content": {"application/json": {"schema": {"type": "object"}, "example": body}}}
        return {method: item}

    product, sku, order, item = ids["product"], ids["sku"], ids["order"], ids["cart_item"]
    paths = {
        "/api/auth/register": operation("post", {"email": "dast@example.com", "password": "Dast2027pass",
                                                 "password_confirmation": "Dast2027pass", "name": "診断"}),
        "/api/auth/login": operation("post", {"email": "dast@example.com", "password": "Dast2027pass"}),
        "/api/auth/me": operation("get"),
        "/api/categories": operation("get"),
        "/api/products": operation("get", parameters=[("keyword", "query", "string", "マグ"),
                                                      ("sort", "query", "string", "newest"),
                                                      ("page", "query", "integer", 1),
                                                      ("category_id", "query", "integer", 1)]),
        "/api/products/{product_id}": operation("get", parameters=[("product_id", "path", "integer", product)]),
    }
    if role == "buyer":
        paths.update({
            "/api/cart": operation("get"),
            "/api/cart/items": operation("post", {"sku_id": sku, "quantity": 1}),
            "/api/cart/items/{cart_item_id}": {**operation("patch", {"quantity": 2}, [("cart_item_id", "path",
                                                                                       "integer", item)])},
            "/api/cart/coupon": {**operation("post", {"coupon_code": "TEN-OFF"}), **operation("delete")},
            "/api/orders": {**operation("get", parameters=[("page", "query", "integer", 1)]),
                            **operation("post", {"recipient_name": "診断 太郎", "postal_code": "1000001",
                                                 "prefecture": "13", "address1": "診断区1-2-3", "address2": "",
                                                 "phone_number": "0312345678"})},
            "/api/orders/{order_id}": operation("get", parameters=[("order_id", "path", "integer", order)]),
            "/api/orders/{order_id}/payment": operation("post", {"mock_instruction": "decline"},
                                                        [("order_id", "path", "integer", order)]),
            "/api/orders/{order_id}/cancel": operation("post", None, [("order_id", "path", "integer", order)]),
        })
    else:
        paths.update({
            "/api/admin/skus": operation("get", parameters=[("sku", "query", "string", "KC"),
                                                            ("product_name", "query", "string", "マグ"),
                                                            ("supplier_code", "query", "string", "SUP-001"),
                                                            ("low_stock_only", "query", "string", "false"),
                                                            ("page", "query", "integer", 1)]),
            "/api/admin/orders": operation("get", parameters=[("order_number", "query", "string", "PO-00000001"),
                                                              ("status", "query", "string", "created"),
                                                              ("ordered_from", "query", "string", "2026-01-01"),
                                                              ("ordered_to", "query", "string", "2030-12-31"),
                                                              ("email", "query", "string", "buyer"),
                                                              ("page", "query", "integer", 1)]),
            "/api/admin/orders/{order_id}": operation("get", parameters=[("order_id", "path", "integer", order)]),
            "/api/admin/orders/{order_id}/ship": operation("post", {"tracking_number": "DAST-1"},
                                                           [("order_id", "path", "integer", order)]),
            "/api/admin/orders/{order_id}/deliver": operation("post", None, [("order_id", "path", "integer", order)]),
            "/api/admin/orders/{order_id}/cancel": operation("post", None, [("order_id", "path", "integer", order)]),
        })
    return {"openapi": "3.0.3", "info": {"title": f"MiniCommerce Web API ({role})", "version": "1"},
            "servers": [{"url": TARGET}], "paths": paths}


# trace: NFR-SC-29, ADDR-008
def main():
    base = os.environ.get("MC_STACK_BASE_URL", "")
    if not base:
        print("[ENVIRONMENT_ERROR] MC_STACK_BASE_URL が指定されていません")
        return 2
    OUT.mkdir(parents=True, exist_ok=True)
    buyer, admin = _account("buyer"), _account("admin")
    buyer_token, admin_token = api_token(base, buyer), api_token(base, admin)
    products = [row for row in _call(base, buyer_token, "GET", "/api/products")["results"] if row["in_stock"]]
    detail = _call(base, buyer_token, "GET", f"/api/products/{products[0]['product_id']}")
    sku = next(row["sku_id"] for row in detail["skus"] if row["in_stock"])
    cart = _call(base, buyer_token, "POST", "/api/cart/items", {"sku_id": sku, "quantity": 1})
    order = _call(base, buyer_token, "POST", "/api/orders", {"recipient_name": "診断 太郎", "postal_code": "1000001",
                                                            "prefecture": "13", "address1": "診断区1-2-3",
                                                            "phone_number": "0312345678"})
    cart = _call(base, buyer_token, "POST", "/api/cart/items", {"sku_id": sku, "quantity": 1})
    ids = {"product": products[0]["product_id"], "sku": sku, "order": order["order_id"],
           "cart_item": cart["items"][0]["cart_item_id"]}
    for role, account, token in (("buyer", buyer, buyer_token), ("admin", admin, admin_token)):
        (OUT / f"zap-{role}.prop").write_text(replacer(screen_session(base, account), token), encoding="utf-8")
        (OUT / f"openapi-{role}.json").write_text(json.dumps(openapi(role, ids), ensure_ascii=False, indent=1),
                                                  encoding="utf-8")
    print(f"診断の準備が完了しました（対象 {TARGET}、画面：購入者・管理者のログイン状態、Web API：{len(openapi('buyer', ids)['paths']) + len(openapi('admin', ids)['paths'])}定義）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
