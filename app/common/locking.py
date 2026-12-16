# trace: ADDR-011
"""初期データ一括投入と Web 処理の直列化ロック部品（ADDR-011）。

固定キー1つの PostgreSQL トランザクション勧告ロックを、投入は排他・Web 側の services は共有で取得する。
各トランザクションの最初のロックとして取得し、トランザクション終了で自動解放される。
nowait・タイムアウトは使わず待ち合わせる（競合専用のエラーを設けない。CMN-19）。
"""
from django.db import connection

# MiniCommerce の直列化用の固定キー（他の用途に使わない）
SERIALIZATION_LOCK_KEY = 72026121601


def _require_transaction():
    if not connection.in_atomic_block:
        raise RuntimeError("直列化ロックはトランザクション内で取得してください。")


def acquire_shared():
    """Web 画面・Web API の services が各トランザクションの最初に取得する共有ロック。"""
    _require_transaction()
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock_shared(%s)", [SERIALIZATION_LOCK_KEY])


def acquire_exclusive():
    """初期データ一括投入がトランザクションの最初に取得する排他ロック。"""
    _require_transaction()
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [SERIALIZATION_LOCK_KEY])
