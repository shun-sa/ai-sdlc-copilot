# trace: ADDR-008
"""共通のエラー型とエラーコード（ADDR-008、受領指定2.1・2.2.1）。

services は判定結果をこれらの例外で返し、Web API 層・画面層がそれぞれの表現へ変換する。
"""


class ErrorCode:
    VALIDATION_ERROR = "VALIDATION_ERROR"
    AUTHENTICATION_REQUIRED = "AUTHENTICATION_REQUIRED"
    INVALID_CREDENTIALS = "INVALID_CREDENTIALS"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    NOT_FOUND = "NOT_FOUND"
    METHOD_NOT_ALLOWED = "METHOD_NOT_ALLOWED"
    INTERNAL_ERROR = "INTERNAL_ERROR"
    PAYMENT_DECLINED = "PAYMENT_DECLINED"
    PAYMENT_SERVICE_ERROR = "PAYMENT_SERVICE_ERROR"
    EMAIL_ALREADY_REGISTERED = "EMAIL_ALREADY_REGISTERED"
    QUANTITY_LIMIT_EXCEEDED = "QUANTITY_LIMIT_EXCEEDED"
    INSUFFICIENT_STOCK = "INSUFFICIENT_STOCK"
    PRODUCT_NOT_AVAILABLE = "PRODUCT_NOT_AVAILABLE"
    CART_EMPTY = "CART_EMPTY"
    COUPON_ALREADY_APPLIED = "COUPON_ALREADY_APPLIED"
    COUPON_NOT_FOUND = "COUPON_NOT_FOUND"
    COUPON_NOT_YET_VALID = "COUPON_NOT_YET_VALID"
    COUPON_EXPIRED = "COUPON_EXPIRED"
    MINIMUM_PURCHASE_NOT_MET = "MINIMUM_PURCHASE_NOT_MET"
    INVALID_ORDER_STATUS = "INVALID_ORDER_STATUS"


HTTP_STATUS = {
    ErrorCode.VALIDATION_ERROR: 400,
    ErrorCode.AUTHENTICATION_REQUIRED: 401,
    ErrorCode.INVALID_CREDENTIALS: 401,
    ErrorCode.PERMISSION_DENIED: 403,
    ErrorCode.NOT_FOUND: 404,
    ErrorCode.METHOD_NOT_ALLOWED: 405,
    ErrorCode.INTERNAL_ERROR: 500,
    ErrorCode.PAYMENT_SERVICE_ERROR: 502,
    ErrorCode.PAYMENT_DECLINED: 409,
    ErrorCode.EMAIL_ALREADY_REGISTERED: 409,
    ErrorCode.QUANTITY_LIMIT_EXCEEDED: 409,
    ErrorCode.INSUFFICIENT_STOCK: 409,
    ErrorCode.PRODUCT_NOT_AVAILABLE: 409,
    ErrorCode.CART_EMPTY: 409,
    ErrorCode.COUPON_ALREADY_APPLIED: 409,
    ErrorCode.COUPON_NOT_FOUND: 409,
    ErrorCode.COUPON_NOT_YET_VALID: 409,
    ErrorCode.COUPON_EXPIRED: 409,
    ErrorCode.MINIMUM_PURCHASE_NOT_MET: 409,
    ErrorCode.INVALID_ORDER_STATUS: 409,
}

DEFAULT_MESSAGES = {
    ErrorCode.VALIDATION_ERROR: "入力内容に誤りがあります。条件を満たさない項目を修正してください。",
    ErrorCode.AUTHENTICATION_REQUIRED: "ログインが必要です。",
    ErrorCode.INVALID_CREDENTIALS: "メールアドレスまたはパスワードが正しくありません。",
    ErrorCode.PERMISSION_DENIED: "この操作を行う権限がありません。",
    ErrorCode.NOT_FOUND: "指定した対象が見つかりません。",
    ErrorCode.METHOD_NOT_ALLOWED: "このメソッドは利用できません。",
    ErrorCode.INTERNAL_ERROR: "システムエラーが発生しました。時間をおいて再実行し、解消しない場合は問い合わせてください。",
    ErrorCode.PAYMENT_DECLINED: "決済が否認され支払が完了していません。注文は注文受付のままで、再度支払えます。",
    ErrorCode.PAYMENT_SERVICE_ERROR: (
        "決済サービスとの連携に失敗し支払が完了していません。注文は注文受付のままで、時間をおいて支払を再実行できます。"
    ),
    ErrorCode.EMAIL_ALREADY_REGISTERED: "入力したメールアドレスは登録済みです。",
    ErrorCode.QUANTITY_LIMIT_EXCEEDED: "同一在庫単位の数量の上限を超えます。",
    ErrorCode.INSUFFICIENT_STOCK: "在庫が不足しています。",
    ErrorCode.PRODUCT_NOT_AVAILABLE: "現在販売していない商品が含まれているため注文を確定できません。",
    ErrorCode.CART_EMPTY: "カートに商品がありません。",
    ErrorCode.COUPON_ALREADY_APPLIED: (
        "クーポンは1枚まで適用できます。別のクーポンを適用するには適用中のクーポンを解除してください。"
    ),
    ErrorCode.COUPON_NOT_FOUND: "入力したクーポンコードのクーポンが見つかりません。",
    ErrorCode.COUPON_NOT_YET_VALID: "クーポンの有効期間前です。",
    ErrorCode.COUPON_EXPIRED: "クーポンの有効期間が終了しています。",
    ErrorCode.MINIMUM_PURCHASE_NOT_MET: "カートの小計がクーポンの最低購入金額に達していません。",
    ErrorCode.INVALID_ORDER_STATUS: "現在の注文状態ではこの操作を行えません。",
}


class ServiceError(Exception):
    """業務処理の判定結果としてのエラー（エラー応答形式の code・message・details・context を持つ）。"""

    default_code = ErrorCode.INTERNAL_ERROR

    def __init__(self, code=None, message=None, *, details=None, context=None):
        self.code = code or self.default_code
        self.message = message or DEFAULT_MESSAGES[self.code]
        self.details = list(details or [])
        self.context = dict(context or {})
        super().__init__(self.code)

    @property
    def status(self):
        return HTTP_STATUS[self.code]


class ValidationFailed(ServiceError):
    default_code = ErrorCode.VALIDATION_ERROR

    def __init__(self, details, message=None):
        super().__init__(ErrorCode.VALIDATION_ERROR, message, details=details)


class AuthenticationRequired(ServiceError):
    default_code = ErrorCode.AUTHENTICATION_REQUIRED


class InvalidCredentials(ServiceError):
    default_code = ErrorCode.INVALID_CREDENTIALS


class PermissionDeniedError(ServiceError):
    default_code = ErrorCode.PERMISSION_DENIED


class NotFoundError(ServiceError):
    default_code = ErrorCode.NOT_FOUND


class BusinessError(ServiceError):
    """業務エラー（ERR-02、409）。"""

    def __init__(self, code, message=None, *, context=None):
        super().__init__(code, message, context=context)


class PaymentServiceError(ServiceError):
    default_code = ErrorCode.PAYMENT_SERVICE_ERROR


class FieldErrors:
    """入力エラーの全項目を集める（CMN-16）。"""

    def __init__(self):
        self.details = []

    def add(self, field, reason):
        self.details.append({"field": field, "reason": reason})

    def has(self, field):
        return any(item["field"] == field for item in self.details)

    def __bool__(self):
        return bool(self.details)

    def raise_if_any(self):
        if self.details:
            raise ValidationFailed(self.details)
