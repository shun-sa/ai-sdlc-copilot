# trace: FR-060, FR-010, FR-020, ADDR-011, ADDR-002
"""初期データ一括投入と Web 処理の直列化ロック（ADDR-011）の単体テスト（一時DBコンテナで実DBの勧告ロックを確認）。

期待値の根拠：FR-060 6.26.9（投入と Web 画面・Web API の同時実行は逐次実行と同じ結果。投入中の要求は投入の完了まで待ち、
競合専用のエラーにしない。初期化指定の完了後は削除前のログイン状態による要求を認証エラー）。
FR-010（商品分類一覧は投入の途中や前後が混在した状態を返さない）。FR-020 E-020-01（画面は SCR-004 へ誘導）。
ADDR-002（投入の排他ロック保持中に届き、共有ロックの取得後に利用者不在となった画面要求は SCR-004 への誘導で、400 にしない）。
"""
import threading
import time

import pytest
from django.db import connection, connections, transaction
from django.test import Client

from catalog import services as catalog
from catalog.models import Category
from common.locking import SERIALIZATION_LOCK_KEY, acquire_exclusive, acquire_shared
from common.tests.unit._helpers import BASE_TIME, make_user

WAIT_LIMIT_SECONDS = 15


# trace: FR-060, ADDR-011
def test_lock_requires_transaction():
    with pytest.raises(RuntimeError):
        acquire_shared()
    with pytest.raises(RuntimeError):
        acquire_exclusive()


# trace: FR-060, ADDR-011
def _waiting_advisory_locks():
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' AND NOT granted AND objid = %s",
            [SERIALIZATION_LOCK_KEY & 0xFFFFFFFF],
        )
        return cursor.fetchone()[0]


# trace: FR-060, FR-010, ADDR-011
@pytest.mark.django_db(transaction=True)
def test_web_service_waits_for_exclusive_load_and_sees_committed_result():
    holding = threading.Event()
    release = threading.Event()
    results = {}

    def loader():
        try:
            with transaction.atomic():
                acquire_exclusive()
                Category.objects.create(code="lock-cat", name="投入分類", depth=1, display_order=0)
                holding.set()
                release.wait(WAIT_LIMIT_SECONDS)
        finally:
            connections.close_all()

    def reader():
        try:
            results["categories"] = [node.code for node in catalog.list_categories()]
        except Exception as error:  # 競合専用のエラーにならないことを確認するため記録する
            results["error"] = error
        finally:
            connections.close_all()

    load_thread = threading.Thread(target=loader)
    load_thread.start()
    assert holding.wait(WAIT_LIMIT_SECONDS)
    read_thread = threading.Thread(target=reader)
    read_thread.start()
    deadline = time.monotonic() + WAIT_LIMIT_SECONDS
    while _waiting_advisory_locks() == 0 and time.monotonic() < deadline:
        time.sleep(0.05)
    # 共有ロックの要求が排他ロックの解放を待っている（投入中の要求は投入の完了まで待つ）
    assert _waiting_advisory_locks() == 1
    assert read_thread.is_alive()
    release.set()
    load_thread.join(WAIT_LIMIT_SECONDS)
    read_thread.join(WAIT_LIMIT_SECONDS)
    assert "error" not in results
    # 後着の照会は先着の投入の確定データを返す（逐次実行「投入→照会」と同じ結果）
    assert results["categories"] == ["lock-cat"]


# trace: FR-060, ADDR-011
@pytest.mark.django_db(transaction=True)
def test_shared_locks_do_not_block_each_other():
    holding = threading.Event()
    release = threading.Event()

    def holder():
        try:
            with transaction.atomic():
                acquire_shared()
                holding.set()
                release.wait(WAIT_LIMIT_SECONDS)
        finally:
            connections.close_all()

    thread = threading.Thread(target=holder)
    thread.start()
    assert holding.wait(WAIT_LIMIT_SECONDS)
    try:
        assert catalog.list_categories() == []
    finally:
        release.set()
        thread.join(WAIT_LIMIT_SECONDS)


# trace: FR-060, FR-020, ADDR-011, ADDR-002
@pytest.mark.django_db(transaction=True)
def test_screen_request_during_reset_load_redirects_to_login(test_support):
    from operations import services as operations

    test_support.set_now(BASE_TIME)
    user = make_user("reset-race@example.com")
    client = Client()
    client.force_login(user)
    holding = threading.Event()
    release = threading.Event()
    results = {}

    def reset_loader():
        try:
            with transaction.atomic():
                acquire_exclusive()
                operations._delete_all()
                holding.set()
                release.wait(WAIT_LIMIT_SECONDS)
        finally:
            connections.close_all()

    def screen_request():
        try:
            results["response"] = client.get("/cart")
        except Exception as error:  # 競合専用のエラー・400 にならないことを確認するため記録する
            results["error"] = error
        finally:
            connections.close_all()

    loader = threading.Thread(target=reset_loader)
    loader.start()
    assert holding.wait(WAIT_LIMIT_SECONDS)
    requester = threading.Thread(target=screen_request)
    requester.start()
    deadline = time.monotonic() + WAIT_LIMIT_SECONDS
    while _waiting_advisory_locks() == 0 and time.monotonic() < deadline:
        time.sleep(0.05)
    assert _waiting_advisory_locks() == 1
    release.set()
    loader.join(WAIT_LIMIT_SECONDS)
    requester.join(WAIT_LIMIT_SECONDS)
    assert "error" not in results
    response = results["response"]
    # 共有ロックの取得後に利用者不在 → 当該セッションを破棄して SCR-004 へ誘導（400 にしない）
    assert response.status_code == 302
    assert response["Location"] == "/login?next=/cart"
