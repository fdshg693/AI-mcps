FROM python:3.13-slim

WORKDIR /app

# uv をインストール (ビルド時だけ使う)
COPY --from=ghcr.io/astral-sh/uv:0.13.15 /uv /usr/local/bin/uv
ENV UV_PYTHON_DOWNLOADS=never

# 依存関係を先にインストール (キャッシュ効率化)。
# 一覧はアンブレラの uv.lock から `task lock:export` が作る。build 系のタスクは先にこれを呼ぶ
COPY dynamic_prompt/requirements.lock.txt dynamic_prompt/requirements.lock.txt
RUN uv venv /app/.venv && uv pip sync --require-hashes dynamic_prompt/requirements.lock.txt

# アプリケーションコードをコピー。
# package_root.py が pyproject.toml と prompts/ をソースの場所から探すので、編集可能な形で入れる。
# 依存は解決させず、一覧に足りないものがあれば `uv pip check` でビルドを止める
COPY dynamic_prompt/ dynamic_prompt/
RUN uv pip install --no-deps -e ./dynamic_prompt && uv pip check

# 環境変数のデフォルト
ENV PATH="/app/.venv/bin:$PATH"
ENV TRANSPORT=http
ENV HOST=0.0.0.0
ENV PORT=8080
ENV DB_PATH=/data/vocab.db

EXPOSE 8080

# `uv run` は起動時に依存を解決し直すことがあるので、入れた環境を直接使う
CMD ["dynamic_prompt"]
