# trace: NFR-AV-01, NFR-EN-01, NFR-EN-02, NFR-EN-03, NFR-EN-04, NFR-EN-05, NFR-EN-07, NFR-EN-08, NFR-EN-09, NFR-EN-12, NFR-LG-01, NFR-LG-04, NFR-LG-05, NFR-MG-01, NFR-OM-06, NFR-OM-17, NFR-OM-19, NFR-PF-16, NFR-PF-17, NFR-SC-01, NFR-SC-06, NFR-SC-07, NFR-SC-08, NFR-SC-15, NFR-SC-23, NFR-SC-25, NFR-SC-26, ADDR-001, ADDR-002, ADDR-005, ADDR-006, ADDR-007, ADDR-010, ADDR-011, ADDR-013, ADDR-015, ADDR-017
"""構成・設定レビューと静的解析・コードレビュー（静的品質・静的セキュリティ）の結合試験。

リポジトリの成果物（compose.yaml・Dockerfile・requirements・settings・テンプレート・Production Code・README・
.env.example・初期データ）を機械的に検査する。期待値は各 NFR の検証方法・目標値と ADDR-013/017 等から導出する。
環境ごとの設定値の反映（NFR-OM-17）と試験用状態（NFR-OM-06）は、別プロセスで設定を読み込んで確認する。
"""
import ast
import importlib.metadata as metadata
import inspect
import json
import math
import os
import re
import subprocess
import sys
import time
from dataclasses import fields
from datetime import datetime
from pathlib import Path

import pytest
from django.conf import settings
from django.db import connection
from django.urls import get_resolver

from common.tests.integration import _helpers as h
from payments.gateway import PaymentRequest

REPO, APP = h.REPO_ROOT, h.APP_ROOT
COMPOSE = (REPO / "compose.yaml").read_text(encoding="utf-8")
DOCKERFILE = (APP / "Dockerfile").read_text(encoding="utf-8")
README = (REPO / "README.md").read_text(encoding="utf-8")
ENV_EXAMPLE = (REPO / ".env.example").read_text(encoding="utf-8")
REQUIREMENTS = (APP / "requirements.txt").read_text(encoding="utf-8")
REQUIREMENTS_DEV = (APP / "requirements-dev.txt").read_text(encoding="utf-8")


# trace: NFR-EN-07, NFR-SC-23, ADDR-007
def _production_files(suffix=".py"):
    for path in sorted(APP.rglob(f"*{suffix}")):
        parts = path.relative_to(APP).parts
        if "tests" in parts or "migrations" in parts or "__pycache__" in parts or ".ruff_cache" in parts:
            continue
        yield path


# trace: NFR-EN-05, ADDR-017
def _screen_files():
    for folder in (APP / "web" / "templates", APP / "web" / "static"):
        yield from sorted(path for path in folder.rglob("*") if path.is_file())


# trace: NFR-OM-06, NFR-OM-17, ADDR-013
def _routes():
    """URL 定義の全経路（URL パターン, 処理するモジュール名）の一覧。"""
    def flatten(patterns, prefix=""):
        for item in patterns:
            if hasattr(item, "url_patterns"):
                yield from flatten(item.url_patterns, prefix + str(item.pattern))
            else:
                yield prefix + str(item.pattern), item.callback.__module__
    return list(flatten(get_resolver().url_patterns))


# trace: NFR-OM-06, NFR-OM-17, ADDR-013
def _load_settings(extra_env, code, prelude=""):
    """config.settings（本番と同じ設定モジュール）を別プロセスで読み込み、code の評価結果を JSON で返す。"""
    environment = {key: value for key, value in os.environ.items()
                   if not key.startswith(("DJANGO_", "SECURE_", "TEST_SUPPORT", "INITIAL_DATA", "TRUSTED_",
                                          "WAITRESS_"))}
    environment.update({"DJANGO_SETTINGS_MODULE": "config.settings", "DJANGO_SECRET_KEY": "x" * 50,
                        "DJANGO_ALLOWED_HOSTS": "localhost", "PYTHONUTF8": "1", "PYTEST_ADDOPTS": ""})
    environment.update(extra_env)
    script = ("import json, django\n"
              "django.setup()\n"
              "from django.conf import settings\n"
              f"{prelude}\n"
              f"print(json.dumps({code}))\n")
    result = subprocess.run([sys.executable, "-c", script], cwd=APP, env=environment, capture_output=True,
                            timeout=120, encoding="utf-8")
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout.strip().splitlines()[-1])


# trace: NFR-AV-01, ADDR-013
def test_no_scheduled_job_requires_stopping_the_service():
    assert not re.search(r"(?im)^\s*(cron|crontab|schedule|celery|apscheduler|beat)\b", COMPOSE + DOCKERFILE)
    dependencies = (REQUIREMENTS + REQUIREMENTS_DEV).lower()
    for package in ("celery", "apscheduler", "django-crontab", "django-q", "rq", "schedule"):
        assert not re.search(rf"(?m)^{re.escape(package)}==", dependencies), package
    commands = sorted(path.stem for path in (APP / "operations" / "management" / "commands").glob("*.py")
                      if path.stem != "__init__")
    assert commands == ["load_initial_data"]
    services = set(re.findall(r"(?m)^  ([a-z0-9_-]+):\s*$", COMPOSE.split("\nservices:\n", 1)[1].split("\nvolumes:\n")[0]))
    assert services == {"app", "db"}


# trace: NFR-EN-01
def test_python_version_is_3_12_in_image_tooling_and_runtime():
    assert re.search(r"(?m)^FROM python:3\.12-slim\s*$", DOCKERFILE)
    assert 'target-version = "py312"' in (APP / "pyproject.toml").read_text(encoding="utf-8")
    assert sys.version_info[:2] == (3, 12)


# trace: NFR-EN-02
@pytest.mark.django_db
def test_database_product_is_postgresql_16_in_compose_and_connected_server():
    assert re.search(r"(?m)^\s+image: postgres:16\s*$", COMPOSE)
    assert settings.DATABASES["default"]["ENGINE"] == "django.db.backends.postgresql"
    with connection.cursor() as cursor:
        cursor.execute("SHOW server_version")
        assert cursor.fetchone()[0].split(".")[0] == "16"


# trace: NFR-EN-03, NFR-EN-07, ADDR-013, ADDR-017
def test_runs_on_container_runtime_without_platform_or_os_specific_dependencies():
    assert "services:" in COMPOSE and "build:" in COMPOSE and "context: ./app" in COMPOSE
    vendor = re.compile(r"\b(boto3|botocore|azure|google\.cloud|gcloud|aws_|AWS_|AZURE_|GCP_|ecs|lambda_handler)\b")
    for path in _production_files():
        source = path.read_text(encoding="utf-8")
        assert not vendor.search(source), path
        assert not re.search(r"\b(sys\.platform|os\.name|platform\.system|winreg|msvcrt|fcntl)\b", source), path
        assert not re.search(r"['\"][A-Za-z]:\\\\", source), path
    assert not re.search(r"(?i)boto|azure|google-cloud", REQUIREMENTS + REQUIREMENTS_DEV)
    assert not any((REPO / name).exists() for name in ("Procfile", "app.yaml", "serverless.yml", "template.yaml"))
    assert re.search(r"(?m)^FROM python:3\.12-slim", DOCKERFILE) and "systemctl" not in DOCKERFILE


# trace: NFR-EN-04, ADDR-013
@pytest.mark.django_db
def test_timezone_and_character_encoding_settings_are_jst_and_utf8():
    assert (settings.TIME_ZONE, settings.USE_TZ, settings.LANGUAGE_CODE) == ("Asia/Tokyo", True, "ja")
    assert settings.DEFAULT_CHARSET.lower() == "utf-8"
    assert settings.DATABASES["default"]["OPTIONS"]["client_encoding"] == "UTF8"
    assert "TZ=Asia/Tokyo" in DOCKERFILE and "LANG=C.UTF-8" in DOCKERFILE
    assert 'POSTGRES_INITDB_ARGS: "--encoding=UTF8"' in COMPOSE and "TZ: Asia/Tokyo" in COMPOSE
    assert '<meta charset="utf-8">' in (APP / "web" / "templates" / "web" / "base.html").read_text(encoding="utf-8")
    with connection.cursor() as cursor:
        cursor.execute("SHOW server_encoding")
        assert cursor.fetchone()[0] == "UTF8"
        cursor.execute("SHOW client_encoding")
        assert cursor.fetchone()[0] == "UTF8"


# trace: NFR-EN-05, ADDR-017
def test_screens_do_not_reference_external_urls_or_cdns():
    external = re.compile(r"""(https?:)?//[A-Za-z0-9.-]+\.[A-Za-z]{2,}|(src|href)\s*=\s*["']https?:""")
    offenders = []
    for path in _screen_files():
        content = path.read_text(encoding="utf-8")
        for match in external.finditer(content):
            offenders.append((path.name, match.group(0)))
    assert offenders == []
    assert "@import" not in (APP / "web" / "static" / "web" / "css" / "site.css").read_text(encoding="utf-8")


# trace: NFR-EN-08, ADDR-017
def test_production_web_ap_server_is_waitress_and_django_dev_server_is_not_used():
    assert re.search(r'(?m)^CMD \["python", "-m", "config\.serve"\]\s*$', DOCKERFILE)
    app_service = COMPOSE.split("\n  app:")[1]
    assert "command:" not in app_service
    for text_value in (DOCKERFILE, COMPOSE, README.split("# AI SDLC Agent Framework")[0]):
        assert "runserver" not in text_value and "waitress-serve" not in text_value
    serve = (APP / "config" / "serve.py").read_text(encoding="utf-8")
    assert "from waitress import serve" in serve and '"ident": ""' in serve
    assert re.search(r"(?m)^waitress==3\.0\.2$", REQUIREMENTS)


# trace: NFR-EN-09
def test_framework_versions_are_pinned_and_no_spa_framework_or_frontend_build_exists():
    assert re.search(r"(?m)^Django==5\.2\.\d+$", REQUIREMENTS)
    assert re.search(r"(?m)^djangorestframework==\d+\.\d+\.\d+$", REQUIREMENTS)
    for line in REQUIREMENTS.splitlines() + REQUIREMENTS_DEV.splitlines():
        if line.strip() and not line.startswith("#"):
            assert re.fullmatch(r"[A-Za-z0-9_.\[\]-]+==[0-9][0-9A-Za-z.]*", line.strip()), line
    for name in ("package.json", "package-lock.json", "yarn.lock", "webpack.config.js", "vite.config.js",
                 "tsconfig.json"):
        assert not list(REPO.glob(f"app/**/{name}")) and not (REPO / name).exists(), name
    for path in _screen_files():
        content = path.read_text(encoding="utf-8")
        assert not re.search(r"\b(react|vue|angular|svelte|jquery)\b", content, re.IGNORECASE), path


# trace: NFR-EN-12, ADDR-017
def test_every_dependency_has_a_known_license_that_is_not_agpl():
    roots = [re.split(r"[=\[]", line)[0] for line in (REQUIREMENTS + "\n" + REQUIREMENTS_DEV).splitlines()
             if line.strip() and not line.startswith("#")]
    roots += ["psycopg-binary"] if "psycopg[binary]" in REQUIREMENTS else []
    seen, queue, licenses = set(), list(roots), {}
    while queue:
        name = queue.pop()
        key = re.sub(r"[-_.]+", "-", name).lower()
        if key in seen:
            continue
        seen.add(key)
        dist = metadata.distribution(name)
        meta = dist.metadata
        classifiers = [value for value in meta.get_all("Classifier") or [] if value.startswith("License ::")]
        declared = " ".join(filter(None, [meta.get("License-Expression"), meta.get("License") or "",
                                          *classifiers]))
        licenses[key] = declared
        for requirement in dist.requires or []:
            if "extra ==" in requirement:
                continue
            marker = requirement.split(";", 1)
            if len(marker) == 2:
                from packaging.markers import Marker
                if not Marker(marker[1]).evaluate():
                    continue
            queue.append(re.split(r"[\s<>=!~;\[(]", requirement, maxsplit=1)[0])
    assert {"django", "djangorestframework", "psycopg", "waitress", "whitenoise", "pytest", "ruff"} <= set(licenses)
    known = re.compile(r"(?i)\b(MIT|BSD|Apache|PSF|Python Software Foundation|LGPL|GNU Lesser|ZPL|Zope Public|MPL)\b")
    for name, declared in licenses.items():
        assert declared.strip(), f"license unknown: {name}"
        assert not re.search(r"(?i)\bAGPL|Affero", declared), name
        assert known.search(declared), (name, declared)
    assert "ZPL 2.1" in README and "MIT" in README


# trace: NFR-LG-01, NFR-SC-06, ADDR-010, ADDR-005
def test_personal_data_has_no_log_export_or_external_transmission_path():
    jsonlog = (APP / "common" / "jsonlog.py").read_text(encoding="utf-8")
    assert "getMessage" not in jsonlog and "record.msg" not in jsonlog and "record.args" not in jsonlog
    routes = " ".join(route for route, _ in _routes())
    assert not re.search(r"(?i)export|csv|download|report|print", routes)
    assert [field.name for field in fields(PaymentRequest)] == ["order_number", "amount", "currency",
                                                                 "mock_instruction"]
    for path in _production_files():
        source = path.read_text(encoding="utf-8")
        assert not re.search(r"\b(urllib\.request|requests\.|httpx|http\.client|smtplib|socket\.)", source), path


# trace: NFR-LG-04
def test_specified_commercial_transactions_notice_is_out_of_scope_by_document_and_routes():
    nfr = (REPO / "docs" / "requirements" / "non_functional_requirements.md").read_text(encoding="utf-8")
    scope = nfr.split("### 1.2")[1].split("\n## ")[0] if "### 1.2" in nfr else nfr
    assert "特定商取引法" in nfr and "OOS-16" in nfr
    assert re.search(r"NFR-LG-04.*本システムの対象外", nfr)
    assert scope.strip()
    routes = " ".join(route for route, _ in _routes())
    assert "tokushoho" not in routes and "legal" not in routes and "law" not in routes


# trace: NFR-LG-05, ADDR-005
def test_no_credit_card_input_storage_or_transmission_field_exists():
    card = re.compile(r"(?i)(card_?number|cardno|\bpan\b|cvv|cvc|security_code|card_?expir|exp_month|exp_year|"
                      r"カード番号|セキュリティコード|有効期限（カード）)")
    for path in list(_production_files()) + list(_production_files(".html")):
        assert not card.search(path.read_text(encoding="utf-8")), path
    for migration in APP.rglob("migrations/*.py"):
        assert not card.search(migration.read_text(encoding="utf-8")), migration
    payment = (APP / "web" / "templates" / "web" / "payment.html").read_text(encoding="utf-8")
    assert set(re.findall(r'name="([a-z_]+)"', payment)) == {"return_to", "mock_instruction"}


# trace: NFR-MG-01, ADDR-011
def test_initial_data_contains_no_orders_carts_payments_histories_or_audit_logs():
    seed = json.loads((APP / "seed" / "initial_data.json").read_text(encoding="utf-8"))
    assert set(seed) == {"users", "suppliers", "categories", "products", "skus", "coupons"}
    from operations import services
    assert set(services.DATASETS) == set(seed)
    banned = re.compile(r"(?i)\b(orders?|carts?|payments?|status_history|audit)\b")
    assert not any(banned.search(key) for key in seed)


# trace: NFR-OM-06, ADDR-006, ADDR-013
TRY_TEST_STATES = """
from datetime import datetime
from common import clock
from common.clock import JST
from common.testsupport import registry
attempts = {"set_now": lambda: registry.set_now(datetime(2027, 1, 1, tzinfo=JST)),
            "payment_fault": lambda: registry.set_payment_fault("delay", delay_seconds=1),
            "failure_point": lambda: registry.enable_failure_point("order_place.after_stock_decrement"),
            "clock": lambda: clock.override_provider(lambda: datetime(2027, 1, 1, tzinfo=JST))}
result = {}
for name, attempt in attempts.items():
    try:
        attempt()
        result[name] = "ALLOWED"
    except Exception as error:
        result[name] = type(error).__name__
result["fault_seen"] = registry.payment_fault() is None
result["failure_seen"] = registry.failure_point_active("order_place.after_stock_decrement")
"""


# trace: NFR-OM-06, ADDR-006, ADDR-013
def test_production_settings_cannot_enable_test_states_and_default_to_secure_values():
    values = _load_settings({}, "{'test_support': settings.TEST_SUPPORT_ENABLED, 'debug': settings.DEBUG, "
                                "'secure_cookies': settings.SECURE_COOKIES, 'ssl': settings.SECURE_SSL_REDIRECT, "
                                "'hsts': settings.SECURE_HSTS_SECONDS, 'reset': settings.INITIAL_DATA_RESET_ALLOWED}")
    assert values == {"test_support": False, "debug": False, "secure_cookies": True, "ssl": True, "hsts": 31536000,
                      "reset": False}
    blocked = _load_settings({}, "result", prelude=TRY_TEST_STATES)
    assert blocked == {"set_now": "TestSupportDisabledError", "payment_fault": "TestSupportDisabledError",
                       "failure_point": "TestSupportDisabledError", "clock": "TestSupportDisabledError",
                       "fault_seen": True, "failure_seen": False}
    for route, _ in _routes():
        assert not re.search(r"(?i)test|support|fault|clock", route), route
    assert not re.search(r"(?m)^TEST_SUPPORT_ENABLED\s*=\s*True", (APP / "config" / "settings.py")
                         .read_text(encoding="utf-8"))
    assert "TEST_SUPPORT_ENABLED = True" in (APP / "config" / "settings_test.py").read_text(encoding="utf-8")


# trace: NFR-OM-06, ADDR-006, ADDR-005
@pytest.mark.django_db
def test_test_support_reproduces_clock_payment_faults_and_order_failure_states(tmp_path, test_support):
    from common import clock
    from common.testsupport import INVALID_RESPONSE_VARIANTS

    fixed = datetime(2027, 4, 30, 23, 59, 59, 999999, tzinfo=h.BASE_TIME.tzinfo)
    test_support.set_now(fixed)
    assert clock.now() == fixed and clock.now_seconds() == fixed.replace(microsecond=0)
    assert h.load(tmp_path)[0]
    buyer = h.api(h.BUYER_A)
    first = h.buy(buyer, ("MUG-001-WH", 1))
    assert first["ordered_at"] == "2027-04-30T23:59:59+09:00"
    test_support.set_payment_fault("delay", delay_seconds=2)
    started = time.monotonic()
    assert h.pay(buyer, first["order_id"]).status_code == 200
    assert time.monotonic() - started >= 2
    for kind, variant in [("connection_error", None)] + [("invalid_response", v) for v in INVALID_RESPONSE_VARIANTS]:
        order = h.buy(buyer, ("MUG-001-WH", 1))
        test_support.set_payment_fault(kind, variant=variant)
        assert h.error_code(h.pay(buyer, order["order_id"])) == "PAYMENT_SERVICE_ERROR", (kind, variant)
    test_support.clear_payment_fault()
    test_support.enable_failure_point("order_place.after_order_insert")
    h.add_item(buyer, "MUG-001-BL", 1)
    assert h.error_code(h.place_order(buyer)) == "INTERNAL_ERROR"


# trace: NFR-OM-17, ADDR-013, ADDR-017
def test_environment_specific_settings_change_without_program_changes():
    code = ("{'debug': settings.DEBUG, 'cookie': settings.SESSION_COOKIE_SECURE, 'csrf': settings.CSRF_COOKIE_SECURE,"
            " 'hosts': settings.ALLOWED_HOSTS, 'db': [settings.DATABASES['default'][k] for k in "
            "('HOST', 'PORT', 'NAME')], 'ssl': settings.SECURE_SSL_REDIRECT, 'hsts': settings.SECURE_HSTS_SECONDS,"
            " 'reset': settings.INITIAL_DATA_RESET_ALLOWED, 'test': settings.TEST_SUPPORT_ENABLED,"
            " 'serve': {k: (sorted(v) if isinstance(v, set) else v) for k, v in "
            "__import__('config.serve', fromlist=['x']).server_options(settings).items()}}")
    env01 = _load_settings({"DJANGO_DEBUG": "false", "SECURE_COOKIES": "false", "SECURE_SSL_REDIRECT": "false",
                            "SECURE_HSTS_SECONDS": "0", "INITIAL_DATA_RESET_ALLOWED": "true",
                            "DJANGO_ALLOWED_HOSTS": "localhost,127.0.0.1", "WAITRESS_THREADS": "4",
                            "POSTGRES_HOST": "db", "POSTGRES_PORT": "5432", "POSTGRES_DB": "env01"}, code)
    env02 = _load_settings({"DJANGO_DEBUG": "false", "SECURE_COOKIES": "true", "SECURE_SSL_REDIRECT": "true",
                            "SECURE_HSTS_SECONDS": "31536000", "INITIAL_DATA_RESET_ALLOWED": "false",
                            "DJANGO_ALLOWED_HOSTS": "shop.example.jp", "WAITRESS_THREADS": "8",
                            "TRUSTED_PROXY": "10.0.0.10", "POSTGRES_HOST": "prod-db", "POSTGRES_PORT": "15432",
                            "POSTGRES_DB": "env02"}, code)
    assert (env01["cookie"], env01["csrf"], env01["ssl"], env01["hsts"], env01["reset"]) == (False, False, False, 0,
                                                                                            True)
    assert (env02["cookie"], env02["csrf"], env02["ssl"], env02["hsts"], env02["reset"]) == (True, True, True,
                                                                                            31536000, False)
    assert env01["hosts"] == ["localhost", "127.0.0.1"] and env02["hosts"] == ["shop.example.jp"]
    assert env01["db"] == ["db", "5432", "env01"] and env02["db"] == ["prod-db", "15432", "env02"]
    assert env01["serve"]["threads"] == 4 and env02["serve"]["threads"] == 8
    assert "trusted_proxy" not in env01["serve"] and env02["serve"]["trusted_proxy"] == "10.0.0.10"
    assert env01["test"] is False and env02["test"] is False
    debug = _load_settings({"DJANGO_DEBUG": "true"}, "{'debug': settings.DEBUG}")
    assert debug == {"debug": True}


# trace: NFR-OM-17, NFR-SC-07, ADDR-013
def test_environment_setting_list_and_example_file_cover_all_variables_without_secret_values():
    source = (APP / "config" / "settings.py").read_text(encoding="utf-8")
    variables = set(re.findall(r'_(?:required|flag|integer|proxy_address)\("([A-Z_]+)"', source))
    variables |= set(re.findall(r'os\.environ\.get\("([A-Z_]+)"', source))
    assert {"DJANGO_SECRET_KEY", "POSTGRES_PASSWORD", "TEST_SUPPORT_ENABLED", "WAITRESS_THREADS"} <= variables
    table = README.split("## 環境別設定一覧")[1].split("\n## ")[0]
    for name in variables:
        assert f"`{name}`" in table or name in table, name
    example = dict(line.split("=", 1) for line in ENV_EXAMPLE.splitlines()
                   if line.strip() and not line.startswith("#") and "=" in line)
    assert example["DJANGO_SECRET_KEY"] == "" and example["POSTGRES_PASSWORD"] == ""
    for name in variables - {"POSTGRES_HOST", "POSTGRES_PORT"}:
        assert name in example, name


# trace: NFR-OM-19
def test_env01_build_and_start_procedure_is_documented_consistently_with_compose():
    section = README.split("## 起動手順（ENV-01：検証環境）")[1].split("\n## ")[0]
    for command in ("docker compose build", "docker compose up -d", "docker compose exec app python manage.py migrate",
                    "load_initial_data seed/initial_data.json --reset", "docker compose exec app ruff check .",
                    ".env.example"):
        assert command in section, command
    assert "127.0.0.1:8000:8000" in COMPOSE and "http://localhost:8000/" in section
    assert (APP / "seed" / "initial_data.json").is_file() and (REPO / ".env.example").is_file()
    assert "run_scoped_tests.py" in README


# trace: NFR-PF-16, ADDR-002, ADDR-017
def test_capacity_can_be_increased_without_program_changes_or_losing_user_state():
    assert settings.SESSION_ENGINE == "django.contrib.sessions.backends.db"
    caches = getattr(settings, "CACHES", {})
    assert all("locmem" not in value.get("BACKEND", "") or "SESSION" not in key for key, value in caches.items())
    from cart.models import Cart, CartItem
    assert Cart._meta.db_table and CartItem._meta.db_table
    runtime_globals = []
    for path in _production_files():
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Global):
                runtime_globals.append((path.relative_to(APP).as_posix(), tuple(node.names)))
    assert runtime_globals and all(item == ("common/clock.py", ("_provider",)) for item in runtime_globals)
    assert "WAITRESS_THREADS" in (APP / "config" / "settings.py").read_text(encoding="utf-8")
    assert "app コンテナの追加" in README


# trace: NFR-PF-17, ADDR-005, ADDR-007
def test_payment_integration_can_be_replaced_without_changing_order_stock_pricing_or_state_logic():
    for name in ("orders", "cart", "pricing", "catalog"):
        for path in (APP / name).glob("*.py"):
            source = path.read_text(encoding="utf-8")
            assert "MockPaymentGateway" not in source, path
    orders_source = (APP / "orders" / "services.py").read_text(encoding="utf-8")
    assert re.search(r"from payments(\.gateway)? import", orders_source) or "payments.gateway" in orders_source
    for path in (APP / "payments").glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imported = {alias.name.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.Import)
                    for alias in node.names}
        imported |= {node.module.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
                     and node.module}
        assert not imported & {"orders", "cart", "pricing", "catalog"}, path
    gateway = (APP / "payments" / "gateway.py").read_text(encoding="utf-8")
    assert "def default_gateway" in gateway and "class PaymentCaller" in gateway


# trace: NFR-SC-01, ADDR-015
def test_passwords_are_only_stored_through_one_way_salted_hashing():
    assert not hasattr(settings, "PASSWORD_HASHERS") or settings.PASSWORD_HASHERS[0].endswith("PBKDF2PasswordHasher")
    for path in _production_files():
        source = path.read_text(encoding="utf-8")
        assert not re.search(r"\.password\s*=\s*(?!None)", source), path
        assert not re.search(r"(?i)\b(fernet|aes|des3|base64\.b64encode\(.*password)", source), path
        assert not re.search(r"(?i)models\.\w+Field\([^)]*plain", source), path
    accounts = (APP / "accounts" / "services.py").read_text(encoding="utf-8")
    loader = (APP / "operations" / "services.py").read_text(encoding="utf-8")
    assert "set_password(" in accounts and ("set_password(" in loader or "make_password(" in loader)
    from accounts.models import User
    assert [field.name for field in User._meta.get_fields() if "password" in field.name] == ["password"]


# trace: NFR-SC-06, ADDR-010
def test_application_code_logs_only_through_the_allow_listed_json_logger():
    for path in _production_files():
        if path.name == "jsonlog.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                owner = node.func.value
                if node.func.attr in ("info", "warning", "error", "exception", "debug", "critical", "log") and \
                        isinstance(owner, ast.Name) and owner.id in ("logger", "log", "logging", "_logger"):
                    pytest.fail(f"direct logging call in {path}:{node.lineno}")
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "print":
                assert path.name in ("load_initial_data.py",), (path, node.lineno)
    for name in ("django.request", "django.server", "django.security", "django.db.backends"):
        assert settings.LOGGING["loggers"][name]["handlers"] == []
    formatter = (APP / "common" / "jsonlog.py").read_text(encoding="utf-8")
    assert "exc_info" not in formatter.split("class JsonLinesFormatter")[1].split("def _emit")[0]


# trace: NFR-SC-07, ADDR-013
def _secret_values():
    """検索に使う秘密情報の値（ENV-01 の .env と試験環境の環境変数にある秘密鍵・DB のパスワード、8文字以上）。"""
    values = {os.environ.get(name) for name in ("POSTGRES_PASSWORD", "DJANGO_SECRET_KEY")}
    local_env = REPO / ".env"
    if local_env.is_file():
        for line in local_env.read_text(encoding="utf-8", errors="ignore").splitlines():
            key, _, value = line.partition("=")
            if key.strip() in ("POSTGRES_PASSWORD", "DJANGO_SECRET_KEY"):
                values.add(value.strip())
    return [value for value in values if value and len(value) >= 8]


# trace: NFR-SC-07, ADDR-013
def test_repository_and_history_contain_no_secret_values():
    tracked = subprocess.run(["git", "-C", str(REPO), "ls-files", "-z"], capture_output=True, timeout=60)
    assert tracked.returncode == 0
    files = [name for name in tracked.stdout.decode("utf-8").split("\0") if name]
    assert ".env" not in files and (REPO / ".env.example").is_file()
    example_ignored = subprocess.run(["git", "-C", str(REPO), "check-ignore", "-q", ".env.example"], timeout=60)
    assert example_ignored.returncode == 1
    secrets = _secret_values()
    assert secrets
    hardcoded = re.compile(r"""(?m)^(?!\s*#).*\b(SECRET_KEY|PASSWORD)\s*=\s*["'][^"'\s]{8,}["']""")
    candidates = {path.relative_to(REPO).as_posix() for path in REPO.rglob("*") if path.is_file()
                  and not {".git", ".ruff_cache", "__pycache__", ".pytest_cache"} & set(path.relative_to(REPO).parts)
                  and path.name != ".env" and path.stat().st_size < 5_000_000} | set(files)
    leaked, hardcoded_files = [], []
    for name in sorted(candidates):
        path = REPO / name
        if not path.is_file() or path.suffix in (".png", ".jpg", ".zip", ".pyc"):
            continue
        content = path.read_text(encoding="utf-8", errors="ignore")
        if any(secret in content for secret in secrets):
            leaked.append(name)
        if path.suffix in (".py", ".yaml", ".yml", ".toml", ".cfg", ".ini") and "tests" not in path.parts:
            if hardcoded.search(content):
                hardcoded_files.append(name)
    assert leaked == [] and hardcoded_files == []
    example = [line for line in ENV_EXAMPLE.splitlines() if re.match(r"(DJANGO_SECRET_KEY|POSTGRES_PASSWORD)=", line)]
    assert example == ["DJANGO_SECRET_KEY=", "POSTGRES_PASSWORD="]
    ignored = subprocess.run(["git", "-C", str(REPO), "check-ignore", ".env"], capture_output=True, timeout=60)
    assert ignored.returncode == 0
    commits_with_secret = []
    for secret in secrets:
        history = subprocess.run(["git", "-C", str(REPO), "log", "--all", "--oneline", "-S", secret],
                                 capture_output=True, timeout=300)
        assert history.returncode == 0
        commits_with_secret += history.stdout.decode("utf-8", "replace").split()
    assert commits_with_secret == []


# trace: NFR-SC-07, ADDR-013
def _env01_secret_values():
    """秘密情報（NFR-SC-07・8.1 節：アプリケーションの秘密鍵、DB への接続に用いる利用者名・パスワード）の値。

    ENV-01 の .env（一時スタックの --env-file、リポジトリ直下の .env があればそれも）と試験環境の環境変数から集める。
    利用者名は短い値でも秘密情報のため、4文字以上を対象にし、前後が英数字・下線でない一致だけを数える。
    """
    names = ("DJANGO_SECRET_KEY", "POSTGRES_USER", "POSTGRES_PASSWORD")
    values = {os.environ.get(name, "") for name in names}
    arguments = h.stack_settings()["compose_args"]
    env_files = [REPO / ".env"] + [Path(arguments[index + 1]) for index, value in enumerate(arguments[:-1])
                                   if value == "--env-file"]
    for env_file in env_files:
        if env_file.is_file():
            for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
                key, _, value = line.partition("=")
                if key.strip() in names:
                    values.add(value.strip())
    return sorted(value for value in values if len(value) >= 4)


# trace: NFR-SC-07, NFR-OM-17, ADDR-013
def test_example_file_and_repository_contain_no_secret_values_including_database_user_name():
    """IT-GF-053：記入例の秘密情報（秘密鍵・DB 利用者名・パスワード）が空欄で、その値が作業ツリー・履歴に0件。

    失敗の内容には秘密情報の値を出さない（該当したファイル名・項目名・件数だけ）。
    """
    problems = []
    example = {}
    for line in ENV_EXAMPLE.splitlines():
        key, separator, value = line.partition("=")
        if separator and not key.lstrip().startswith("#"):
            example[key.strip()] = value.strip()
    for name in ("DJANGO_SECRET_KEY", "POSTGRES_USER", "POSTGRES_PASSWORD"):
        if name not in example:
            problems.append(f".env.example に {name} の記入欄がない")
        elif example[name] != "":
            problems.append(f".env.example の {name} に値がある（秘密情報の記入欄は空欄であること）")
    secrets = _env01_secret_values()
    if not any(os.environ.get(name) for name in ("POSTGRES_USER", "POSTGRES_PASSWORD")):
        problems.append("試験環境に DB の利用者名・パスワードが与えられていない（検索する値がない）")
    patterns = [re.compile(r"(?<![A-Za-z0-9_])" + re.escape(value) + r"(?![A-Za-z0-9_])") for value in secrets]
    tracked = subprocess.run(["git", "-C", str(REPO), "ls-files", "-z"], capture_output=True, timeout=60)
    assert tracked.returncode == 0
    files = {name for name in tracked.stdout.decode("utf-8").split("\0") if name}
    candidates = {path.relative_to(REPO).as_posix() for path in REPO.rglob("*") if path.is_file()
                  and not {".git", ".ruff_cache", "__pycache__", ".pytest_cache"} & set(path.relative_to(REPO).parts)
                  and path.name != ".env" and path.stat().st_size < 5_000_000} | files
    leaked = []
    for name in sorted(candidates):
        path = REPO / name
        if not path.is_file() or path.suffix in (".png", ".jpg", ".zip", ".pyc"):
            continue
        content = path.read_text(encoding="utf-8", errors="ignore")
        if any(pattern.search(content) for pattern in patterns):
            leaked.append(name)
    if leaked:
        problems.append(f"秘密情報の値を含むファイル {len(leaked)}件：{leaked}")
    commits = 0
    for value in secrets:
        history = subprocess.run(["git", "-C", str(REPO), "log", "--all", "--oneline", "-S", value],
                                 capture_output=True, timeout=300)
        assert history.returncode == 0
        commits += len([row for row in history.stdout.decode("utf-8", "replace").splitlines() if row.strip()])
    if commits:
        problems.append(f"秘密情報の値を含む履歴のコミット {commits}件")
    assert problems == [], problems


# trace: NFR-SC-08, ADDR-001
def test_api_login_state_values_are_generated_from_a_csprng_with_at_least_128_bits():
    source = (APP / "accounts" / "tokens.py").read_text(encoding="utf-8")
    assert "SessionStore" in source and ".create()" in source
    assert not re.search(r"\b(random\.|uuid1|time\.time|hashlib\.md5|datetime\.now)", source)
    from django.contrib.sessions.backends import base
    from django.contrib.sessions.backends.base import VALID_KEY_CHARS
    from django.utils.crypto import get_random_string
    assert "get_random_string(32, VALID_KEY_CHARS)" in inspect.getsource(base.SessionBase._get_new_session_key)
    assert "secrets.choice" in inspect.getsource(get_random_string)
    assert 32 * math.log2(len(set(VALID_KEY_CHARS))) >= 128


# trace: NFR-SC-15, ADDR-011, ADDR-007
def test_initial_data_load_cannot_be_started_from_screens_or_web_api():
    routes = _routes()
    assert routes and all(not module.startswith("operations") for _, module in routes)
    assert not any(re.search(r"(?i)load|seed|initial|import|reset", route) for route, _ in routes)
    for folder in ("web", "accounts", "catalog", "cart", "orders", "common"):
        for path in (APP / folder).glob("*.py"):
            source = path.read_text(encoding="utf-8")
            assert "call_command" not in source and "load_initial_data" not in source, path
            assert not re.search(r"from operations|import operations", source), path


# trace: NFR-SC-23, ADDR-010, ADDR-011
def test_no_code_updates_or_deletes_audit_logs_or_status_history_except_reset_deletion():
    offenders = []
    for path in _production_files():
        source = path.read_text(encoding="utf-8")
        for match in re.finditer(r"(AuditLog|OrderStatusHistory|status_history)[\w.()\[\]=\"', ]*?\.(update|delete|"
                                 r"bulk_update|save)\(", source):
            offenders.append((path.relative_to(APP).as_posix(), match.group(0)[:80]))
    allowed = [item for item in offenders if item[0] == "operations/services.py" and "OrderStatusHistory" in item[1]
               and "delete" in item[1]]
    assert sorted(set(offenders) - set(allowed)) == []
    models = (APP / "audit" / "models.py").read_text(encoding="utf-8")
    assert "AppendOnlyError" in models and "def save" in models and "def delete" in models
    orders_models = (APP / "orders" / "models.py").read_text(encoding="utf-8")
    assert "AppendOnlyRecordError" in orders_models
    operations = (APP / "operations" / "services.py").read_text(encoding="utf-8")
    assert "AuditLog.objects" not in operations.split("def _delete_all")[1].split("\ndef ")[0]


# trace: NFR-SC-25
def test_verification_data_is_fictional_and_no_production_data_restore_is_provided():
    seed = json.loads((APP / "seed" / "initial_data.json").read_text(encoding="utf-8"))
    assert all(user["email"].endswith("@example.com") for user in seed["users"])
    assert all(re.search(r"検証|架空", user["name"]) for user in seed["users"])
    assert all(re.search(r"架空", supplier["name"]) for supplier in seed["suppliers"])
    assert "架空データ" in README
    assert not re.search(r"(?i)pg_restore|psql .*<|restore", COMPOSE + DOCKERFILE + README.split(
        "# AI SDLC Agent Framework")[0])


# trace: NFR-SC-26, ADDR-013
def test_published_ports_are_bound_to_loopback_and_database_is_reached_internally():
    ports = re.findall(r'(?m)^\s+- "([^"]+)"\s*$', COMPOSE.split("volumes:\n  db-data")[0])
    published = [entry for entry in ports if re.fullmatch(r"[\d.]*:?\d+:\d+", entry)]
    assert sorted(published) == ["127.0.0.1:5432:5432", "127.0.0.1:8000:8000"]
    assert "POSTGRES_HOST: db" in COMPOSE
    assert settings.DATABASES["default"]["HOST"] in ("db", os.environ.get("POSTGRES_HOST"))
    assert "network_mode: host" not in COMPOSE and "0.0.0.0:" not in COMPOSE
