# trace: ADDR-007, ADDR-010
from django.apps import AppConfig


class CommonConfig(AppConfig):
    name = "common"
    verbose_name = "共通"

    def ready(self):
        # 500 応答となる処理されなかった例外の LOG-02（ビューの外のミドルウェア等を含む全経路。ADDR-010）
        from django.core.signals import got_request_exception

        from common.middleware import log_unhandled_exception

        got_request_exception.connect(log_unhandled_exception, dispatch_uid="minicommerce.log_unhandled_exception")
