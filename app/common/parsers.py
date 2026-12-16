# trace: ADDR-008, ADDR-010
"""Web API の要求本文の JSON パーサー（ADDR-008：解析できない本文は VALIDATION_ERROR（field=body）、ADDR-010：LOG-02）。

DRF の JSONParser は解析時の ValueError だけを ParseError にするため、入れ子が非常に深い本文で Python の json の解析が
出す RecursionError がシステムエラー（500・LOG-02）となっていた（SR-IMPL-007）。本文の解析中に生じた RecursionError に
限って ParseError へ変換し、共通の例外ハンドラーで VALIDATION_ERROR（field=body）として LOG-02 を出さない。
ビュー・業務処理で生じた RecursionError は従来どおりシステムエラーのまま扱う。
本文は各ビューが①認証・②権限の判定後に json_body で初めて読むため、判定順序（ADDR-008）は変わらない。

DRF の APIView を import しないモジュールに置く（設定の DEFAULT_PARSER_CLASSES から読み込まれるため）。
"""
from rest_framework.exceptions import ParseError
from rest_framework.parsers import JSONParser


# trace: ADDR-008
class JsonBodyParser(JSONParser):
    """JSONParser の解析失敗の扱いを、入れ子が深すぎて解析できない本文にも広げる。"""

    def parse(self, stream, media_type=None, parser_context=None):
        try:
            return super().parse(stream, media_type, parser_context)
        except RecursionError:
            raise ParseError() from None
