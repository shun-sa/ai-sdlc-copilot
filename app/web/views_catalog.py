# trace: ADDR-008, ADDR-002, ADDR-014
"""来訪者・購入者向けの商品画面（SCR-001 商品一覧、SCR-002 商品詳細・カートに入れる）。

業務ルールは catalog・cart の services を呼び出し、画面側に重複実装しない（CMN-34）。成功時は PRG で遷移する（ADDR-014）。
"""
from urllib.parse import urlencode

from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_POST

from accounts.choices import Role
from cart import services as cart
from catalog import services as catalog
from common import values
from common.errors import BusinessError, ErrorCode, ValidationFailed
from web.screen import field_error_map, form_int, form_value, note_error, screen

SEARCH_ERROR = "検索条件に誤りがあります。条件を指定し直してください。"
FIELD_LABELS = {"category_id": "商品分類", "keyword": "キーワード", "sort": "並び順", "page": "ページ"}
SORT_OPTIONS = (
    (catalog.SORT_NEWEST, "新着順"),
    (catalog.SORT_PRICE_ASC, "価格の安い順"),
    (catalog.SORT_PRICE_DESC, "価格の高い順"),
    (catalog.SORT_NAME, "商品名順"),
)


# trace: ADDR-008
def page_links(page):
    """UI-13：前後2ページ以内・先頭・最終ページへの移動。"""
    if page is None or page.total_pages <= 1:
        return None
    current = page.page
    last = page.total_pages
    numbers = [number for number in range(max(1, current - 2), min(last, current + 2) + 1)]
    return {
        "current": current,
        "last": last,
        "numbers": numbers,
        "previous": current - 1 if current > 1 else None,
        "next": current + 1 if current < last else None,
        "show_first": 1 not in numbers,
        "show_last": last not in numbers,
    }


# trace: ADDR-008
@require_GET
@screen("web.product_list")
def product_list(request):
    params = request.GET
    query = {
        "category_id": params.get("category_id", ""),
        "keyword": params.get("keyword", ""),
        "sort": params.get("sort", "") or catalog.SORT_NEWEST,
    }
    categories = catalog.list_categories()
    page = None
    search_errors = []
    error_message = None
    try:
        page = catalog.search_products(category_id=params.get("category_id"), keyword=params.get("keyword"),
                                       sort=params.get("sort"), page=params.get("page"))
    except ValidationFailed as error:
        note_error(request, error)
        fields = {item["field"] for item in error.details}
        unusable = any(item["reason"] == values.UNUSABLE_CHARACTER_REASON for item in error.details)
        if fields == {"keyword"} and not unusable:
            error_message = "キーワードは50文字以内で入力してください。"
        else:
            error_message = SEARCH_ERROR
            search_errors = [f"{FIELD_LABELS.get(item['field'], item['field'])}：{item['reason']}"
                             for item in error.details]
    selected = None
    if page is not None and query["category_id"]:
        selected = next((node for node in categories if str(node.category_id) == query["category_id"].strip()), None)
    return render(request, "web/product_list.html", {
        "categories": categories,
        "selected_category": selected,
        "query": query,
        "paging_query": urlencode({key: value for key, value in query.items() if value}),
        "sort_options": SORT_OPTIONS,
        "page": page,
        "links": page_links(page),
        "error_message": error_message,
        "search_errors": search_errors,
        "search_context": {"category_id": query["category_id"], "sort": query["sort"]},
    })


# trace: ADDR-008
def _detail_context(request, product, *, form=None, error_message=None, field_errors=None):
    skus = list(product.skus.all())
    in_stock_ids = {sku.pk for sku in skus if catalog.is_in_stock(sku.stock_quantity)}
    can_add = not (request.user.is_authenticated and request.user.role == Role.ADMIN)
    first_in_stock = next((sku for sku in skus if sku.pk in in_stock_ids), None)
    selected = (form or {}).get("sku_id") or (str(first_in_stock.pk) if first_in_stock else "")
    return {
        "product": product,
        "skus": skus,
        "in_stock_ids": in_stock_ids,
        "all_out_of_stock": not in_stock_ids,
        "can_add_to_cart": can_add,
        "form": {"sku_id": str(selected), "quantity": (form or {}).get("quantity", "1")},
        "error_message": error_message,
        "field_errors": field_errors or {},
    }


# trace: ADDR-008
@require_GET
@screen("web.product_detail")
def product_detail(request, product_id):
    product = catalog.get_product(product_id)
    return render(request, "web/product_detail.html", _detail_context(request, product))


# trace: ADDR-008, ADDR-014
@require_POST
@screen("web.cart_add_item", login=True, roles=(Role.BUYER,))
def product_add_to_cart(request, product_id):
    """SCR-002-OP01 カートに入れる（FR-021）。来訪者はログインへ誘導し、ログイン後に本画面へ戻る。"""
    product = catalog.get_product(product_id)
    form = {"sku_id": form_value(request, "sku_id") or "", "quantity": form_value(request, "quantity") or ""}
    try:
        snapshot = cart.add_item(request.user.pk, sku_id=form_int(form["sku_id"]),
                                 quantity=form_int(form["quantity"]))
    except ValidationFailed as error:
        note_error(request, error)
        errors = field_error_map(error.details)
        if "quantity" in errors:
            errors["quantity"] = ["数量は1以上の整数で入力してください。"]
        if "sku_id" in errors:
            errors["sku_id"] = ["規格を選択してください。"]
        return render(request, "web/product_detail.html",
                      _detail_context(request, product, form=form, field_errors=errors))
    except BusinessError as error:
        note_error(request, error)
        if error.code == ErrorCode.QUANTITY_LIMIT_EXCEEDED:
            message = f"同じ規格は1注文につき10個までです（現在のカート内数量：{error.context['current_quantity']}個）。"
        elif error.code == ErrorCode.INSUFFICIENT_STOCK:
            message = f"在庫が不足しています（現在の在庫数量：{error.context['items'][0]['stock_quantity']}個）。"
        else:
            message = error.message
        return render(request, "web/product_detail.html",
                      _detail_context(request, product, form=form, error_message=message))
    added = next((line for line in snapshot.items if str(line.sku_id) == str(form_int(form["sku_id"]))), None)
    spec = added.spec_name if added else ""
    messages.success(request, f"カートに追加しました（{spec}、{form_int(form['quantity'])}個）。")
    return redirect("web:product-detail", product_id=product.pk)
