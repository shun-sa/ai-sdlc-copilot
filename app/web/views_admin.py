# trace: ADDR-008, ADDR-003, ADDR-014
"""管理者向け画面（SCR-101 在庫単位一覧、SCR-102 注文一覧、SCR-103 注文詳細・出荷登録・配達完了登録・キャンセル）。

業務ルールは catalog・orders の services を呼び出す（FR-040〜FR-045）。購入者が要求した場合は権限なし（SCR-901）。
"""
from urllib.parse import urlencode

from django.contrib import messages
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from accounts.choices import Role
from catalog import services as catalog
from common.errors import BusinessError, ValidationFailed
from orders import services as orders
from orders.choices import OrderStatus
from web.display import STATUS_LABELS
from web.screen import field_error_map, form_value, note_error, screen
from web.views_catalog import page_links

SEARCH_ERROR = "検索条件に誤りがあります。条件を指定し直してください。"
SKU_FIELD_LABELS = {"sku": "SKU", "product_name": "商品名", "supplier_code": "仕入先", "low_stock_only": "低在庫のみ",
                    "page": "ページ"}
ADMIN_REFUND_NOTE = "返金は本システム外で5営業日以内に行ってください。"


# trace: ADDR-008
@require_GET
@screen("web.admin_sku_list", login=True, roles=(Role.ADMIN,))
def sku_list(request):
    """SCR-101 在庫単位一覧（管理）（FR-040）。"""
    params = request.GET
    query = {key: params.get(key, "") for key in ("sku", "product_name", "supplier_code", "low_stock_only")}
    page = None
    search_errors = []
    try:
        page = catalog.list_skus_for_admin(user_id=request.user.pk, sku=params.get("sku"),
                                           product_name=params.get("product_name"),
                                           supplier_code=params.get("supplier_code"),
                                           low_stock_only=params.get("low_stock_only"), page=params.get("page"))
    except ValidationFailed as error:
        note_error(request, error)
        search_errors = [f"{SKU_FIELD_LABELS.get(item['field'], item['field'])}：{item['reason']}"
                         for item in error.details]
    paging_query = urlencode({key: value for key, value in query.items() if value})
    low_stock_ids = {sku.pk for sku in page.results if catalog.is_low_stock(sku.stock_quantity)} if page else set()
    return render(request, "web/admin/sku_list.html", {
        "page": page,
        "links": page_links(page),
        "query": query,
        "paging_query": paging_query,
        "suppliers": catalog.list_suppliers(),
        "search_errors": search_errors,
        "error_message": SEARCH_ERROR if search_errors else None,
        "low_stock_ids": low_stock_ids,
    })


# trace: ADDR-008
def _order_list_messages(details):
    errors = field_error_map(details)
    result = {}
    if "ordered_from" in errors and any("より後" in reason for reason in errors["ordered_from"]):
        result["ordered_from"] = ["注文日（開始）には注文日（終了）以前の日付を指定してください。"]
    elif "ordered_from" in errors:
        result["ordered_from"] = ["日付を正しく入力してください。"]
    if "ordered_to" in errors:
        result["ordered_to"] = ["日付を正しく入力してください。"]
    if "order_number" in errors:
        result["order_number"] = ["注文番号は「PO-」と数字8桁で入力してください。"]
    for name in ("status", "email", "page"):
        if name in errors:
            result[name] = errors[name]
    return result


# trace: ADDR-008
@require_GET
@screen("web.admin_order_list", login=True, roles=(Role.ADMIN,))
def order_list(request):
    """SCR-102 注文一覧（管理）（FR-041）。管理者のログイン後のトップ画面。"""
    params = request.GET
    query = {key: params.get(key, "") for key in ("order_number", "ordered_from", "ordered_to", "email")}
    query["status"] = params.getlist("status")
    page = None
    field_errors = {}
    try:
        page = orders.admin_list_orders(request.user.pk, order_number=params.get("order_number"),
                                        statuses=params.getlist("status"), ordered_from=params.get("ordered_from"),
                                        ordered_to=params.get("ordered_to"), email=params.get("email"),
                                        page=params.get("page"))
    except ValidationFailed as error:
        note_error(request, error)
        field_errors = _order_list_messages(error.details)
    pairs = [(key, value) for key, value in query.items() if key != "status" and value]
    pairs += [("status", value) for value in query["status"]]
    paging_query = urlencode(pairs)
    back_query = urlencode(pairs + ([("page", params.get("page"))] if params.get("page") else []))
    return render(request, "web/admin/order_list.html", {
        "page": page,
        "links": page_links(page),
        "query": query,
        "paging_query": paging_query,
        "back_query": back_query,
        "statuses": list(OrderStatus.choices),
        "field_errors": field_errors,
        "error_message": SEARCH_ERROR if "page" in field_errors else None,
    })


# trace: ADDR-008
def _detail_url(order_id, back):
    url = reverse("web:admin-order-detail", kwargs={"order_id": order_id})
    return f"{url}?{urlencode({'back': back})}" if back else url


# trace: ADDR-008
def _render_detail(request, order_id, *, tracking_input="", tracking_error=None):
    bundle = orders.admin_get_order(request.user.pk, order_id)
    back = request.GET.get("back") or request.POST.get("back") or ""
    return render(request, "web/admin/order_detail.html", {
        "bundle": bundle,
        "back": back,
        "back_url": reverse("web:admin-order-list") + (f"?{back}" if back else ""),
        "tracking_input": tracking_input,
        "tracking_error": tracking_error,
        "refund_note": ADMIN_REFUND_NOTE,
    })


# trace: ADDR-008
@require_GET
@screen("web.admin_order_detail", login=True, roles=(Role.ADMIN,))
def order_detail(request, order_id):
    """SCR-103 注文詳細（管理）（FR-042）。"""
    return _render_detail(request, order_id)


# trace: ADDR-008, ADDR-003, ADDR-014
def _status_failure(request, order_id, error, operation):
    note_error(request, error)
    status = STATUS_LABELS.get(error.context.get("current_status"), "")
    messages.error(request, f"この注文は{operation}できません（現在の状態：{status}）。")
    return redirect(_detail_url(order_id, request.POST.get("back")))


# trace: ADDR-008, ADDR-003, ADDR-014
@require_POST
@screen("web.admin_order_ship", login=True, roles=(Role.ADMIN,))
def order_ship(request, order_id):
    """SCR-103-OP01 出荷登録（FR-043）。"""
    tracking = form_value(request, "tracking_number") or ""
    try:
        orders.ship(request.user.pk, order_id, tracking_number=tracking)
    except ValidationFailed as error:
        note_error(request, error)
        return _render_detail(request, order_id, tracking_input=tracking,
                              tracking_error="配送伝票番号は英数字とハイフンの30文字以内で入力してください。")
    except BusinessError as error:
        return _status_failure(request, order_id, error, "出荷登録")
    messages.success(request, "出荷登録しました。")
    return redirect(_detail_url(order_id, request.POST.get("back")))


# trace: ADDR-008, ADDR-003, ADDR-014
@require_POST
@screen("web.admin_order_deliver", login=True, roles=(Role.ADMIN,))
def order_deliver(request, order_id):
    """SCR-103-OP02 配達完了登録（FR-044）。"""
    try:
        orders.deliver(request.user.pk, order_id)
    except BusinessError as error:
        return _status_failure(request, order_id, error, "配達完了登録")
    messages.success(request, "配達完了を登録しました。")
    return redirect(_detail_url(order_id, request.POST.get("back")))


# trace: ADDR-008, ADDR-003, ADDR-014
@require_POST
@screen("web.admin_order_cancel", login=True, roles=(Role.ADMIN,))
def order_cancel(request, order_id):
    """SCR-103-OP03 キャンセル（FR-045）。"""
    try:
        orders.admin_cancel(request.user.pk, order_id)
    except BusinessError as error:
        return _status_failure(request, order_id, error, "キャンセル")
    messages.success(request, "注文をキャンセルしました。在庫を戻しました。")
    return redirect(_detail_url(order_id, request.POST.get("back")))
