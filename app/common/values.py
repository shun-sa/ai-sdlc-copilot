# trace: ADDR-008
"""要求値の解釈と応答値の表現の共通部品（ADDR-008、受領指定2.1、CMN-15・CMN-29）。

- 本文の int は JSON の整数だけ（真偽値・文字列・小数・指数表記は不可）
- クエリ・パスの int は半角数字だけからなる値を10進で解釈する
- 文字列は前後の空白（半角・全角スペース、タブ、改行）を除去してから判定する（パスワードを除く）
- 文字列に使用できない文字（NUL（U+0000）・対になっていないサロゲート）を含む値は入力形式の誤りとする
  （NFR-SC-04・NFR-US-03・SR-IMPL-006）。データベースに保存・照合できない値を問合せへ渡さない。
- 日時は秒単位の +09:00 付き ISO 8601 で返す
"""
import re

from common.clock import JST

# PostgreSQL bigint の上限。これを超える識別子は存在しないものとして扱う。
MAX_IDENTIFIER = 9223372036854775807
# 半角数字の10進解釈で扱う有効桁数の上限（bigint の桁数）。これを超える値は MAX_IDENTIFIER より大きい値として扱い、
# 巨大な桁数の文字列を整数へ変換しない（Python の整数変換の桁数制限による ValueError を避ける。SR-IMPL-001）。
_MAX_SIGNIFICANT_DIGITS = len(str(MAX_IDENTIFIER))
OUT_OF_RANGE = MAX_IDENTIFIER + 1

_DIGITS = re.compile(r"[0-9]+")
# 使用できない文字：NUL（PostgreSQL のテキストに格納できない）と、対になっていないサロゲート
# （U+D800〜U+DFFF。UTF-8 で符号化できない。NFR-US-03）。JSON の \u0000・\ud800 等やフォームの %00 で届く。
_UNUSABLE_CHARACTERS = re.compile(r"[\x00\ud800-\udfff]")
UNUSABLE_CHARACTER_REASON = "使用できない文字（NUL 文字または不正な文字コード）が含まれています。"


class _Invalid:
    """型・形式が不正であることを表す値。reason は既定の理由の代わりに通知する理由（なければ None）。"""

    def __init__(self, reason=None):
        self.reason = reason

    def __repr__(self):
        return "INVALID"

    def __bool__(self):
        return False


INVALID = _Invalid()
# 文字列だが使用できない文字を含む値（入力形式の誤り。SR-IMPL-006）
UNUSABLE = _Invalid(UNUSABLE_CHARACTER_REASON)


# trace: ADDR-008
def is_invalid(value):
    return isinstance(value, _Invalid)


# trace: ADDR-008
def invalid_reason(value, default):
    """INVALID の値に対して通知する理由。使用できない文字を含む値はその旨、それ以外は default。"""
    reason = value.reason if isinstance(value, _Invalid) else None
    return reason or default


# trace: ADDR-008
def has_unusable_characters(value):
    """文字列に使用できない文字（NUL・対になっていないサロゲート）が含まれるか。"""
    return isinstance(value, str) and _UNUSABLE_CHARACTERS.search(value) is not None


# trace: ADDR-008
def text(value):
    """JSON 文字列を前後の空白除去後の値で返す。None は None、文字列以外は INVALID、使用できない文字を含む値は UNUSABLE。"""
    if value is None:
        return None
    if not isinstance(value, str):
        return INVALID
    if has_unusable_characters(value):
        return UNUSABLE
    return value.strip()


# trace: ADDR-008
def raw_text(value):
    """パスワード等、前後の空白を除去しない文字列。None は None、文字列以外は INVALID、使用できない文字を含む値は UNUSABLE。"""
    if value is None:
        return None
    if not isinstance(value, str):
        return INVALID
    if has_unusable_characters(value):
        return UNUSABLE
    return value


def json_int(value):
    """本文の int。None は None、JSON の整数以外は INVALID。"""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        return INVALID
    return value


def decimal_int(digits):
    """半角数字だけからなる文字列を10進で解釈する。bigint の範囲を超える桁数は OUT_OF_RANGE（範囲外の値）とする。"""
    significant = digits.lstrip("0")
    if len(significant) > _MAX_SIGNIFICANT_DIGITS:
        return OUT_OF_RANGE
    return int(significant or "0")


def query_int(value):
    """クエリの int。省略・0文字は None、半角数字だけでなければ INVALID。"""
    if value is None:
        return None
    if not isinstance(value, str):
        return INVALID
    value = value.strip()
    if value == "":
        return None
    if not _DIGITS.fullmatch(value):
        return INVALID
    return decimal_int(value)


def identifier(value):
    """パス等で指定された識別子。解釈できない値・範囲外は None（対象なしとして扱う。CMN-18）。"""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        number = value
    elif isinstance(value, str) and _DIGITS.fullmatch(value):
        number = decimal_int(value)
    else:
        return None
    if number < 1 or number > MAX_IDENTIFIER:
        return None
    return number


def iso_datetime(value):
    """秒単位の +09:00 付き ISO 8601 文字列。None は None。"""
    if value is None:
        return None
    return value.astimezone(JST).replace(microsecond=0).isoformat()


def iso_date(value):
    if value is None:
        return None
    return value.isoformat()
