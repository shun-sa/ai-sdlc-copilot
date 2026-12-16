# trace: ADDR-008, ADDR-004, ADDR-014
"""購入者の注文画面（SCR-007 注文完了、SCR-008 支払（模擬決済）、SCR-009 注文履歴一覧、SCR-010 注文詳細）。

業務ルールは orders の services を呼び出す（FR-031〜FR-034）。購入者には決済記録の内容を表示しない（MSG-04）。
"""
from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from accounts.choices import Role
from common.errors import BusinessError, ErrorCode, PaymentServiceError, ValidationFailed
from orders import services as orders
from orders.choices import OrderStatus
from payments.choices import MockInstruction
from web.display import STATUS_LABELS
from web.screen import form_value, note_error, screen
from web.views_catalog import page_links

REFUND_NOTE = "返金は当社が5営業日以内に行います。"


# trace: ADDR-008
@require_GET
@screen("web.order_complete", login=True, roles=(Role.BUYER,))
def order_complete(request, order_id):
    """SCR-007 注文完了（再表示で注文確定は再実行されない）。"""
    bundle = orders.get_my_order(request.user.pk, order_id)
    return render(request, "web/order_complete.html", {"bundle": bundle})


# trace: ADDR-008, ADDR-004, ADDR-014
@require_http_methods(["GET", "POST"])
@screen("web.order_payment", login=True, roles=(Role.BUYER,))
def order_payment(request, order_id):
    """SCR-008 支払（FR-031）。表示は注文受付の注文だけ。"""
    if request.method == "GET":
        bundle = orders.get_my_order(request.user.pk, order_id)
        if bundle.order.status != OrderStatus.CREATED:
            messages.error(request, f"この注文は支払できません（現在の状態：{STATUS_LABELS[bundle.order.status]}）。")
            return redirect("web:order-detail", order_id=bundle.order.pk)
        return render(request, "web/payment.html", {"bundle": bundle, "selected": MockInstruction.APPROVE.value})
    selected = form_value(request, "mock_instruction") or ""
    try:
        bundle = orders.pay(request.user.pk, order_id, mock_instruction=form_value(request, "mock_instruction"))
    except ValidationFailed as error:
        note_error(request, error)
        return _render_payment(request, order_id, selected, "模擬決済の結果を選択してください。", field_error=True)
    except PaymentServiceError as error:
        note_error(request, error)
        return _render_payment(request, order_id, selected, "決済サービスとの通信でエラーが発生しました。"
                               "お支払いは完了していません。時間をおいて再度お支払いください。")
    except BusinessError as error:
        note_error(request, error)
        if error.code == ErrorCode.PAYMENT_DECLINED:
            return _render_payment(request, order_id, selected,
                                   "決済が承認されませんでした。お支払いは完了していません。再度お支払いください。")
        status = STATUS_LABELS.get(error.context.get("current_status"), "")
        messages.error(request, f"この注文は支払できません（現在の状態：{status}）。")
        return redirect("web:order-detail", order_id=order_id)
    messages.success(request, "支払が完了しました。")
    return redirect("web:order-detail", order_id=bundle.order.pk)


# trace: ADDR-008
def _render_payment(request, order_id, selected, message, *, field_error=False):
    bundle = orders.get_my_order(request.user.pk, order_id)
    return render(request, "web/payment.html", {
        "bundle": bundle,
        "selected": selected or MockInstruction.APPROVE.value,
        "error_message": None if field_error else message,
        "field_error": message if field_error else None,
    })


# trace: ADDR-008
@require_GET
@screen("web.order_list", login=True, roles=(Role.BUYER,))
def order_list(request):
    """SCR-009 注文履歴一覧（FR-032）。"""
    page = None
    search_errors = []
    try:
        page = orders.list_my_orders(request.user.pk, page=request.GET.get("page"))
    except ValidationFailed as error:
        note_error(request, error)
        search_errors = [f"ページ：{item['reason']}" for item in error.details]
    return render(request, "web/order_list.html", {"page": page, "links": page_links(page),
                                                   "search_errors": search_errors})


# trace: ADDR-008
@require_GET
@screen("web.order_detail", login=True, roles=(Role.BUYER,))
def order_detail(request, order_id):
    """SCR-010 注文詳細（FR-033）。"""
    bundle = orders.get_my_order(request.user.pk, order_id)
    return render(request, "web/order_detail.html", {"bundle": bundle, "refund_note": REFUND_NOTE})


# trace: ADDR-008, ADDR-014
@require_POST
@screen("web.order_cancel", login=True, roles=(Role.BUYER,))
def order_cancel(request, order_id):
    """SCR-010-OP02 キャンセルする（FR-034）。確認メッセージは画面で表示する（MSG-01）。"""
    try:
        bundle = orders.cancel_my_order(request.user.pk, order_id)
    except BusinessError as error:
        note_error(request, error)
        status = STATUS_LABELS.get(error.context.get("current_status"), "")
        messages.error(request, f"この注文はキャンセルできません（現在の状態：{status}）。")
        return redirect("web:order-detail", order_id=order_id)
    message = "注文をキャンセルしました。"
    if bundle.order.paid_at is not None:
        message += REFUND_NOTE
    messages.success(request, message)
    return redirect("web:order-detail", order_id=bundle.order.pk)
