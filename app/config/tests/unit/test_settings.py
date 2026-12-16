# trace: NFR-OM-17, NFR-SC-10, ADDR-013, ADDR-017
"""環境別設定（config.settings の環境変数の解釈）と起動設定（config.serve）の単体テスト。

期待値の根拠：NFR-OM-17（環境ごとに異なる設定値をプログラムを変更せずに変更できる）、ADDR-013（未設定時は本番安全側の既定値、
秘密情報は既定値を持たず未設定は設定エラー）、ADDR-017（ident 空で製品名を出さない、TRUSTED_PROXY 指定時だけ
x-forwarded-proto を信頼）、NFR-SC-10（本番でデバッグ情報を出さない）。
"""
from types import SimpleNamespace
from unittest import mock

import pytest
from django.core.exceptions import ImproperlyConfigured

from config import serve, settings


# trace: NFR-OM-17, ADDR-013
def test_required_variable(monkeypatch):
    monkeypatch.setenv("MC_REQUIRED_X", "value")
    assert settings._required("MC_REQUIRED_X") == "value"
    monkeypatch.setenv("MC_REQUIRED_X", "  ")
    with pytest.raises(ImproperlyConfigured):
        settings._required("MC_REQUIRED_X")
    monkeypatch.delenv("MC_REQUIRED_X")
    with pytest.raises(ImproperlyConfigured):
        settings._required("MC_REQUIRED_X")


# trace: NFR-OM-17, ADDR-013
@pytest.mark.parametrize(("raw", "default", "expected"), [(None, True, True), ("", False, False), ("true", False, True),
                                                           ("false", True, False)])
def test_flag_values(monkeypatch, raw, default, expected):
    if raw is None:
        monkeypatch.delenv("MC_FLAG_X", raising=False)
    else:
        monkeypatch.setenv("MC_FLAG_X", raw)
    assert settings._flag("MC_FLAG_X", default) is expected


# trace: NFR-OM-17, ADDR-013
@pytest.mark.parametrize("raw", ["True", "1", "yes", " true"])
def test_flag_rejects_other_spellings(monkeypatch, raw):
    monkeypatch.setenv("MC_FLAG_X", raw)
    with pytest.raises(ImproperlyConfigured):
        settings._flag("MC_FLAG_X", False)


# trace: NFR-OM-17, ADDR-017
def test_integer_values(monkeypatch):
    monkeypatch.delenv("MC_INT_X", raising=False)
    assert settings._integer("MC_INT_X", 4, 1) == 4
    monkeypatch.setenv("MC_INT_X", "8")
    assert settings._integer("MC_INT_X", 4, 1) == 8
    for bad in ("0", "-1", "a", "1" * 11, "2.5"):
        monkeypatch.setenv("MC_INT_X", bad)
        with pytest.raises(ImproperlyConfigured):
            settings._integer("MC_INT_X", 4, 1)


# trace: NFR-OM-17, ADDR-017
def test_proxy_address(monkeypatch):
    monkeypatch.delenv("MC_PROXY_X", raising=False)
    assert settings._proxy_address("MC_PROXY_X") is None
    monkeypatch.setenv("MC_PROXY_X", "10.0.0.1")
    assert settings._proxy_address("MC_PROXY_X") == "10.0.0.1"
    for bad in ("*", "10.0.0.1,10.0.0.2", "proxy.local"):
        monkeypatch.setenv("MC_PROXY_X", bad)
        with pytest.raises(ImproperlyConfigured):
            settings._proxy_address("MC_PROXY_X")


# trace: NFR-OM-17, NFR-SC-10, ADDR-013
def test_secure_defaults_in_loaded_settings():
    from django.conf import settings as django_settings

    assert django_settings.DEBUG is False
    assert django_settings.SESSION_COOKIE_HTTPONLY is True
    assert django_settings.X_FRAME_OPTIONS == "DENY"
    assert django_settings.REST_FRAMEWORK["DEFAULT_RENDERER_CLASSES"] == ["rest_framework.renderers.JSONRenderer"]


# trace: NFR-OM-17, NFR-SC-10, ADDR-017
def test_server_options_without_proxy():
    options = serve.server_options(SimpleNamespace(WAITRESS_THREADS=6, TRUSTED_PROXY=None))
    assert options == {"listen": "0.0.0.0:8000", "ident": "", "threads": 6}


# trace: NFR-OM-17, ADDR-017
def test_server_options_with_trusted_proxy():
    options = serve.server_options(SimpleNamespace(WAITRESS_THREADS=4, TRUSTED_PROXY="10.0.0.1"))
    assert options["trusted_proxy"] == "10.0.0.1"
    assert options["trusted_proxy_headers"] == {"x-forwarded-proto"}
    assert options["clear_untrusted_proxy_headers"] is True


# trace: NFR-OM-17, ADDR-017
def test_main_serves_wsgi_application_with_options():
    with mock.patch("waitress.serve") as served:
        serve.main()
    application, = served.call_args.args
    assert callable(application)
    assert served.call_args.kwargs["ident"] == ""
