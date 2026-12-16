# trace: ADDR-008, ADDR-013
"""Web API の内容交渉（ADDR-008・ADDR-013：JSON だけで応答し、ブラウザ表示 API を提供しない）。

DRF の APIView を import しないモジュールに置く（設定の DEFAULT_CONTENT_NEGOTIATION_CLASS から読み込まれるため）。
"""
from rest_framework.negotiation import DefaultContentNegotiation


class JsonOnlyNegotiation(DefaultContentNegotiation):
    """Accept ヘッダーにかかわらず JSON で応答する。"""

    def select_renderer(self, request, renderers, format_suffix=None):
        renderer = renderers[0]
        return renderer, renderer.media_type
