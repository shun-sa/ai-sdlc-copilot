# trace: ADDR-013, ADDR-017
# MiniCommerce app コンテナ。依存の取得は docker compose build 時のみ（NFR-EN-05）。
# ENV-01・ENV-02 とも同じ起動コマンド（waitress。ADDR-017）で、Django 付属の開発用サーバーは使わない（NFR-EN-08）。
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    TZ=Asia/Tokyo \
    LANG=C.UTF-8

# 試験・静的解析ツール（pytest・ruff 等）の導入。既定は本番安全側の false（ADDR-013）。ENV-01 は compose.yaml で true を指定する。
ARG INSTALL_DEV=false

WORKDIR /workspace/app

COPY requirements.txt requirements-dev.txt ./
RUN pip install -r requirements.txt \
    && if [ "$INSTALL_DEV" = "true" ]; then pip install -r requirements-dev.txt; fi

COPY . .

RUN useradd --create-home --uid 1000 appuser
USER appuser

EXPOSE 8000

# ENV-01・ENV-02 共通の起動（waitress が 0.0.0.0:8000 で待ち受ける。config/serve.py）。
CMD ["python", "-m", "config.serve"]
