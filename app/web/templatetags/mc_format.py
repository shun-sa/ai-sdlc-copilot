# trace: ADDR-009
"""画面の表示規約（UI-23〜UI-33）のテンプレートフィルタ。表示名への変換は画面だけで行う（ADDR-009）。"""
from django import template

from catalog.choices import DiscountType
from common.clock import JST
from pricing.services import price_including_tax
from web import display

register = template.Library()

DASH = "－"


@register.filter
def yen(value):
    """「1,234円」の形式（UI-24）。"""
    if value is None:
        return DASH
    return f"{int(value):,}円"


@register.filter
def price_pair(value):
    """「1,100円（税込）／1,000円（税抜）」の形式（UI-25）。"""
    return f"{price_including_tax(int(value)):,}円（税込）／{int(value):,}円（税抜）"


@register.filter
def datetime_jp(value):
    """「YYYY/MM/DD HH:MM」（UI-23）。未設定は「－」（UI-32）。"""
    if value is None:
        return DASH
    return value.astimezone(JST).strftime("%Y/%m/%d %H:%M")


@register.filter
def status_label(value):
    if value is None:
        return DASH
    return display.STATUS_LABELS.get(value, value)


@register.filter
def payment_label(value):
    return display.PAYMENT_LABELS.get(value, value)


@register.filter
def discount_label(value):
    return display.DISCOUNT_LABELS.get(value, value)


@register.filter
def role_label(value):
    return display.ROLE_LABELS.get(value, value)


@register.filter
def prefecture_label(value):
    return display.PREFECTURE_NAMES.get(value, value)


@register.filter
def inapplicable_label(value):
    return display.INAPPLICABLE_LABELS.get(value, value)


@register.filter
def discount_text(coupon):
    """定額は「1,000円引き」、定率は「10%引き」。"""
    if coupon is None:
        return DASH
    if coupon.discount_type == DiscountType.PERCENTAGE:
        return f"{coupon.discount_value}%引き"
    return f"{int(coupon.discount_value):,}円引き"


@register.filter
def postal(value):
    """「123-4567」の形式（UI-33）。"""
    if not value:
        return DASH
    return f"{value[:3]}-{value[3:]}"


@register.filter
def dash(value):
    """未設定値は「－」（UI-32）。"""
    return DASH if value in (None, "") else value


@register.filter
def field_errors(errors, name):
    """入力エラーの項目別の理由（UI-29）。"""
    if not errors:
        return []
    return errors.get(name, [])


@register.filter
def get_item(mapping, key):
    if not mapping:
        return ""
    return mapping.get(key, "")
