# trace: ADDR-017, ADDR-010, ADDR-013
"""ENV-01・ENV-02 共通の起動（`python -m config.serve`。ADDR-017）。

WSGI サーバー waitress が config.wsgi:application を 0.0.0.0:8000 で配信する（Django 付属の開発用サーバーは使わない）。
- ident は空（Server ヘッダーを送らず、waitress のエラー本文にも製品名を出さない）。expose_tracebacks は有効にしない。
- スレッド数は設定 WAITRESS_THREADS（環境変数）。
- TLS 終端配下の HTTPS 判定は、設定 TRUSTED_PROXY がある場合だけ x-forwarded-proto を信頼して行う。
- ログ設定（ADDR-010 の JSON Lines ハンドラー）は config.wsgi の読込み時（django.setup()）にルートロガーへ設定され、
  waitress の logging.basicConfig() は平文のハンドラーを追加しない。
"""
import os

LISTEN = "0.0.0.0:8000"
TRUSTED_PROXY_HEADERS = frozenset({"x-forwarded-proto"})


# trace: ADDR-017, ADDR-013
def server_options(settings):
    """waitress.serve() へ渡す引数（Django の設定値から決める）。"""
    options = {"listen": LISTEN, "ident": "", "threads": settings.WAITRESS_THREADS}
    if settings.TRUSTED_PROXY:
        options.update(
            trusted_proxy=settings.TRUSTED_PROXY,
            trusted_proxy_headers=set(TRUSTED_PROXY_HEADERS),
            clear_untrusted_proxy_headers=True,
        )
    return options


# trace: ADDR-017, ADDR-010
def main():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    # 設定の読込みとログ設定（ルートロガーの JSON Lines ハンドラー）を waitress の起動より前に行う。
    from config.wsgi import application
    from django.conf import settings
    from waitress import serve

    serve(application, **server_options(settings))


if __name__ == "__main__":
    main()
