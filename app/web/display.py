# trace: ADDR-009
"""画面の表示名（MSG-06、UI-27）。コード値の表示名への変換は画面だけで行う（ADDR-009）。"""
from accounts.choices import Role
from catalog.choices import DiscountType
from orders.choices import OrderStatus
from payments.choices import PaymentResult
from pricing import services as pricing

PREFECTURES = (
    ("01", "北海道"), ("02", "青森県"), ("03", "岩手県"), ("04", "宮城県"), ("05", "秋田県"), ("06", "山形県"),
    ("07", "福島県"), ("08", "茨城県"), ("09", "栃木県"), ("10", "群馬県"), ("11", "埼玉県"), ("12", "千葉県"),
    ("13", "東京都"), ("14", "神奈川県"), ("15", "新潟県"), ("16", "富山県"), ("17", "石川県"), ("18", "福井県"),
    ("19", "山梨県"), ("20", "長野県"), ("21", "岐阜県"), ("22", "静岡県"), ("23", "愛知県"), ("24", "三重県"),
    ("25", "滋賀県"), ("26", "京都府"), ("27", "大阪府"), ("28", "兵庫県"), ("29", "奈良県"), ("30", "和歌山県"),
    ("31", "鳥取県"), ("32", "島根県"), ("33", "岡山県"), ("34", "広島県"), ("35", "山口県"), ("36", "徳島県"),
    ("37", "香川県"), ("38", "愛媛県"), ("39", "高知県"), ("40", "福岡県"), ("41", "佐賀県"), ("42", "長崎県"),
    ("43", "熊本県"), ("44", "大分県"), ("45", "宮崎県"), ("46", "鹿児島県"), ("47", "沖縄県"),
)
PREFECTURE_NAMES = dict(PREFECTURES)

STATUS_LABELS = dict(OrderStatus.choices)
PAYMENT_LABELS = dict(PaymentResult.choices)
DISCOUNT_LABELS = dict(DiscountType.choices)
ROLE_LABELS = dict(Role.choices)

INAPPLICABLE_LABELS = {
    pricing.REASON_NOT_YET_VALID: "有効期間の開始前です",
    pricing.REASON_EXPIRED: "有効期間が終了しています",
    pricing.REASON_MINIMUM_PURCHASE_NOT_MET: "小計が最低購入金額に達していません",
    pricing.REASON_CART_EMPTY: "カートに商品がありません",
}
