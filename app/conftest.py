# trace: ADDR-006, ADDR-001
"""pytest の共通 fixture（TASK-020、ADDR-006）。rootdir は app/（app/pyproject.toml の [tool.pytest.ini_options]）。

試験支援レジストリ（現在日時の固定・模擬決済の障害・注文確定途中の障害点）を試験ごとに初期化して提供する。
個々の試験ケースは Unit Test・Integration Test 工程が各アプリの tests/unit・tests/integration に作成する（ADDR-007）。
DB の接続先は環境変数 POSTGRES_* で決まり、pytest-django が接続先サーバーに一時DB test_<POSTGRES_DB> を作成・破棄する。
"""
import pytest


# trace: ADDR-006
@pytest.fixture
def test_support():
    """試験支援レジストリ。試験の前後で状態を初期化する（config.settings_test で TEST_SUPPORT_ENABLED=True）。"""
    from common.testsupport import registry

    registry.reset()
    yield registry
    registry.reset()


# trace: ADDR-001
@pytest.fixture
def api_client():
    """Web API 用のクライアント（Cookie ではなく Authorization: Bearer で認証する）。"""
    from rest_framework.test import APIClient

    return APIClient()
