# trace: NFR-OM-01, NFR-OM-11, NFR-SC-06, ADDR-010
"""対になっていないサロゲートを含むログ項目の出力（common.jsonlog、ADDR-010・LOG-05）の単体テスト。

期待値の根拠：NFR-OM-01（アプリケーションログを機械的に解析できる形式で出力する）、NFR-OM-11（LOG-01〜LOG-07 を
定めた内容で出力する。LOG-05 は違反のデータ名・行番号・項目・理由）、NFR-SC-06（項目の値を出さない）、
ADDR-010（許可項目だけを1行1件の JSON（UTF-8）で標準出力へ出す）。QR-IMPL-018 の回帰。
"""
import io
import json
import logging

import pytest

from common import jsonlog


# trace: NFR-OM-01, ADDR-010
@pytest.fixture
def utf8_stream():
    """本番と同じフォーマッタで、UTF-8（不正な文字は例外）のバイト列へ書き出すハンドラー。"""
    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding="utf-8", errors="strict", newline="\n", write_through=True)
    handler = logging.StreamHandler(stream)
    handler.setFormatter(jsonlog.JsonLinesFormatter())
    logger = logging.getLogger(jsonlog.LOGGER_NAME)
    previous = logger.level
    logger.setLevel(logging.DEBUG)
    logger.addHandler(handler)
    yield raw
    logger.removeHandler(handler)
    logger.setLevel(previous)


# trace: NFR-OM-01, NFR-OM-11, ADDR-010
def test_job_log_with_lone_surrogate_is_output_as_one_utf8_line(utf8_stream, monkeypatch):
    # 項目名（定義ファイルのキー）に対になっていないサロゲートがあっても、行が欠落せず1件1行の UTF-8 の JSON になる
    errors = []
    monkeypatch.setattr(logging.Handler, "handleError", lambda self, record: errors.append(record))
    jsonlog.job(job_name="initial_data_load", result="failure", counts={"users": 0},
                violations=[{"dataset": "users", "row": 1, "field": "x\ud800y", "reason": "未定義の項目です。"},
                            {"dataset": "users", "row": 2, "field": "\udfff", "reason": "r"}])
    assert errors == []
    lines = utf8_stream.getvalue().decode("utf-8").splitlines()
    assert len(lines) == 1
    row = json.loads(lines[0])
    assert row["log_type"] == "job" and row["result"] == "failure"
    assert [item["field"] for item in row["violations"]] == ["x\ud800y", "\udfff"]
    assert row["violations"][0]["reason"] == "未定義の項目です。"


# trace: NFR-OM-01, ADDR-010
def test_formatter_escapes_only_lone_surrogates():
    record = logging.LogRecord(jsonlog.LOGGER_NAME, logging.INFO, __file__, 1, "job", None, None)
    record.mc_event = {"log_type": "job", "job": "日本語のジョブ\ud800", "result": "success"}
    line = jsonlog.JsonLinesFormatter().format(record)
    line.encode("utf-8")
    assert "\n" not in line
    assert "日本語のジョブ\\ud800" in line
    plain = logging.LogRecord(jsonlog.LOGGER_NAME, logging.INFO, __file__, 1, "job", None, None)
    plain.mc_event = {"log_type": "job", "job": "日本語のジョブ\U00020bb7", "result": "success"}
    plain_line = jsonlog.JsonLinesFormatter().format(plain)
    # サロゲートを含まない行は変えない（UTF-8 の文字はエスケープせずそのまま出す）
    assert "日本語のジョブ\U00020bb7" in plain_line and "\\u" not in plain_line
    assert json.loads(plain_line)["job"] == "日本語のジョブ\U00020bb7"
