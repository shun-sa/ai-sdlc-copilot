# trace: ADDR-006
"""業務の判定・記録に使う現在日時の取得点（ADDR-006）。

既定は実時刻（JST・秒未満を保持）を返す時刻供給を1つだけ持ち、試験用の置換口を1つだけ公開する。
置換口は設定 TEST_SUPPORT_ENABLED が偽なら例外を送出する。本モジュールは試験支援レジストリに依存しない。
"""
import threading
from datetime import datetime
from zoneinfo import ZoneInfo

from django.conf import settings

JST = ZoneInfo("Asia/Tokyo")


class TestSupportDisabledError(RuntimeError):
    """試験支援が無効な設定で試験用の状態を設定しようとした。"""

    __test__ = False


def _system_now():
    return datetime.now(tz=JST)


_lock = threading.Lock()
_provider = _system_now


def now():
    """業務の現在日時（JST、秒未満を保持）。"""
    with _lock:
        provider = _provider
    value = provider()
    if value.tzinfo is None:
        raise ValueError("現在日時はタイムゾーン付きで与える必要があります。")
    return value.astimezone(JST)


def now_seconds():
    """業務の判定・記録に使う現在日時（秒未満を切り捨て。CMN-29）。"""
    return now().replace(microsecond=0)


def override_provider(provider):
    """試験用の置換口（TEST_SUPPORT_ENABLED が真のときだけ）。"""
    global _provider
    if not getattr(settings, "TEST_SUPPORT_ENABLED", False):
        raise TestSupportDisabledError("試験支援が無効な設定では現在日時を置き換えられません。")
    with _lock:
        _provider = provider


def restore_provider():
    """実時刻の時刻供給へ戻す。"""
    global _provider
    with _lock:
        _provider = _system_now
