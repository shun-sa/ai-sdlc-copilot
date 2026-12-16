# trace: ADDR-008, ADDR-014, ADDR-003
"""カート（SCR-005）・注文手続き（SCR-006）の画面（FR-020〜FR-025、FR-030）。

業務ルールは cart・orders の services を呼び出す。成功時は PRG で遷移し、エラー時は入力値を保持して再表示する。
二重送信は同梱の JavaScript（ADDR-014）とサーバー側の排他（ADDR-003）で防ぐ。
"""
from datetime import datetime

from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from accounts.choices import Role
from cart import services as cart
from common.clock import JST
from common.errors import BusinessError, ErrorCode, ValidationFailed
from orders import services as orders
from web.display import PREFECTURES
from web.screen import field_error_map, form_int, form_value, note_error, screen

SHIPPING_FIELDS = ("recipient_name", "postal_code", "prefecture", "address1", "address2", "phone_number")


# trace: ADDR-008
def _period_text(context):
    def fmt(text):
        return datetime.fromisoformat(text).astimezone(JST).strftime("%Y/%m/%d %H:%M")

    return f"{fmt(context['valid_from'])}〜{fmt(context['valid_to'])}"


# trace: ADDR-008
def _render_cart(request, snapshot, *, error_message=None, item_errors=None, item_inputs=None, coupon_input="",
                 coupon_errors=None, status=200):
    return render(request, "web/cart.html", {
        "cart": snapshot,
        "error_message": error_message,
        "item_errors": item_errors or {},
        "item_inputs": item_inputs or {},
        "coupon_input": coupon_input,
        "coupon_errors": coupon_errors or [],
    }, status=status)


# trace: ADDR-008
@require_GET
@screen("web.cart", login=True, roles=(Role.BUYER,))
def cart_view(request):
    """SCR-005 カート（FR-020）。"""
    return _render_cart(request, cart.view_cart(request.user.pk))


# trace: ADDR-008
def _quantity_business_message(error):
    if error.code == ErrorCode.QUANTITY_LIMIT_EXCEEDED:
        return f"同じ規格は1注文につき10個までです（現在のカート内数量：{error.context['current_quantity']}個）。"
    if error.code == ErrorCode.INSUFFICIENT_STOCK:
        return f"在庫が不足しています（現在の在庫数量：{error.context['items'][0]['stock_quantity']}個）。"
    return error.message


# trace: ADDR-008, ADDR-014
@require_POST
@screen("web.cart_change_quantity", login=True, roles=(Role.BUYER,))
def cart_change_quantity(request, cart_item_id):
    """SCR-005-OP01 数量を変更（FR-022）。"""
    raw = form_value(request, "quantity") or ""
    try:
        cart.change_quantity(request.user.pk, cart_item_id, quantity=form_int(raw))
    except ValidationFailed as error:
        note_error(request, error)
        return _render_cart(request, cart.view_cart(request.user.pk),
                            item_errors={str(cart_item_id): "数量は1以上の整数で入力してください。"},
                            item_inputs={str(cart_item_id): raw})
    except BusinessError as error:
        # 業務エラーは画面上部のメッセージ領域（UI-08）に表示し、入力した数量を保持する（UI-29）。
        note_error(request, error)
        return _render_cart(request, cart.view_cart(request.user.pk),
                            error_message=_quantity_business_message(error),
                            item_inputs={str(cart_item_id): raw})
    messages.success(request, "数量を変更しました。")
    return redirect("web:cart")


# trace: ADDR-008, ADDR-014
@require_POST
@screen("web.cart_remove_item", login=True, roles=(Role.BUYER,))
def cart_remove_item(request, cart_item_id):
    """SCR-005-OP02 削除（FR-023）。確認メッセージは画面で表示する（MSG-01）。"""
    cart.remove_item(request.user.pk, cart_item_id)
    messages.success(request, "カートから削除しました。")
    return redirect("web:cart")


# trace: ADDR-008
def _coupon_message(error):
    code = error.code
    if code == ErrorCode.CART_EMPTY:
        return "カートに商品がないため、クーポンを適用できません。"
    if code == ErrorCode.COUPON_ALREADY_APPLIED:
        return (f"クーポンは1注文につき1枚までです（適用中のクーポン：{error.context['applied_coupon_code']}）。"
                "別のクーポンを使う場合は、適用中のクーポンを解除してください。")
    if code == ErrorCode.COUPON_NOT_FOUND:
        return "入力したクーポンコードは存在しません。"
    if code == ErrorCode.COUPON_NOT_YET_VALID:
        return f"このクーポンは有効期間の開始前です（有効期間：{_period_text(error.context)}）。"
    if code == ErrorCode.COUPON_EXPIRED:
        return f"このクーポンは有効期間が終了しています（有効期間：{_period_text(error.context)}）。"
    if code == ErrorCode.MINIMUM_PURCHASE_NOT_MET:
        return (f"小計が最低購入金額に達していません（最低購入金額：{error.context['min_purchase_amount']:,}円、"
                f"現在の小計：{error.context['subtotal']:,}円）。")
    return error.message


# trace: ADDR-008, ADDR-014
@require_POST
@screen("web.cart_apply_coupon", login=True, roles=(Role.BUYER,))
def cart_apply_coupon(request):
    """SCR-005-OP03 クーポンの適用（FR-024）。"""
    raw = form_value(request, "coupon_code") or ""
    try:
        cart.apply_coupon(request.user.pk, coupon_code=raw)
    except ValidationFailed as error:
        note_error(request, error)
        return _render_cart(request, cart.view_cart(request.user.pk), coupon_input=raw,
                            coupon_errors=["クーポンコードは英字・数字・ハイフンの20文字以内で入力してください。"])
    except BusinessError as error:
        note_error(request, error)
        return _render_cart(request, cart.view_cart(request.user.pk), coupon_input=raw,
                            error_message=_coupon_message(error))
    messages.success(request, "クーポンを適用しました。")
    return redirect("web:cart")


# trace: ADDR-008, ADDR-014
@require_POST
@screen("web.cart_remove_coupon", login=True, roles=(Role.BUYER,))
def cart_remove_coupon(request):
    """SCR-005-OP04 クーポンの解除（FR-025）。"""
    cart.remove_coupon(request.user.pk)
    messages.success(request, "クーポンを解除しました。")
    return redirect("web:cart")


# trace: ADDR-008
def _checkout_message(error, snapshot):
    names = {line.sku_id: f"{line.product_name}（{line.spec_name}）" for line in snapshot.items}
    code = error.code
    if code == ErrorCode.PRODUCT_NOT_AVAILABLE:
        listed = "、".join(names.get(sku_id, str(sku_id)) for sku_id in error.context["sku_ids"])
        return f"販売を終了した商品がカートに含まれています。カートから削除してください。（{listed}）"
    if code == ErrorCode.QUANTITY_LIMIT_EXCEEDED:
        target = names.get(error.context["sku_id"], str(error.context["sku_id"]))
        return (f"同じ規格は1注文につき10個までです（対象：{target}、カート内数量：{error.context['current_quantity']}個）。"
                "カートで数量を変更してください。")
    if code in (ErrorCode.COUPON_NOT_YET_VALID, ErrorCode.COUPON_EXPIRED):
        return (f"適用中のクーポンは利用できません（有効期間：{_period_text(error.context)}）。"
                "カートでクーポンを解除するか、条件を満たしてから注文してください。")
    if code == ErrorCode.MINIMUM_PURCHASE_NOT_MET:
        return (f"適用中のクーポンは利用できません（最低購入金額：{error.context['min_purchase_amount']:,}円、"
                f"現在の小計：{error.context['subtotal']:,}円）。カートでクーポンを解除するか、条件を満たしてから注文してください。")
    if code == ErrorCode.INSUFFICIENT_STOCK:
        listed = "、".join(f"{item['sku']}：現在の在庫数量{item['stock_quantity']}個" for item in error.context["items"])
        return f"在庫が不足している商品があります。カートで数量を変更してください。（{listed}）"
    return error.message


# trace: ADDR-008, ADDR-014, ADDR-003
@require_http_methods(["GET", "POST"])
@screen("web.checkout", login=True, roles=(Role.BUYER,))
def checkout(request):
    """SCR-006 注文手続き（配送先入力・確認）と注文確定（FR-030）。"""
    if request.method == "GET":
        snapshot = cart.view_cart(request.user.pk)
        if not snapshot.items:
            messages.error(request, "カートに商品がありません。")
            return redirect("web:cart")
        form = {name: "" for name in SHIPPING_FIELDS}
        form["recipient_name"] = request.user.name
        return _render_checkout(request, snapshot, form)
    # 注文確定の前にカート照会を行わない（カートが空の場合に利用中カートを作成しない。E-030-04）
    form = {name: form_value(request, name) or "" for name in SHIPPING_FIELDS}
    try:
        bundle = orders.place_order(request.user.pk, {name: form_value(request, name) for name in SHIPPING_FIELDS})
    except ValidationFailed as error:
        note_error(request, error)
        return _render_checkout(request, cart.view_cart(request.user.pk), form,
                                field_errors=field_error_map(error.details))
    except BusinessError as error:
        note_error(request, error)
        if error.code == ErrorCode.CART_EMPTY:
            messages.error(request, "カートに商品がありません。")
            return redirect("web:cart")
        snapshot = cart.view_cart(request.user.pk)
        return _render_checkout(request, snapshot, form, error_message=_checkout_message(error, snapshot))
    return redirect("web:order-complete", order_id=bundle.order.pk)


# trace: ADDR-008
def _render_checkout(request, snapshot, form, *, field_errors=None, error_message=None):
    return render(request, "web/checkout.html", {
        "cart": snapshot,
        "form": form,
        "field_errors": field_errors or {},
        "error_message": error_message,
        "prefectures": PREFECTURES,
        "confirm_total": f"{snapshot.breakdown.total_amount:,}",
    })
