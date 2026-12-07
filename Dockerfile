FROM python:3.12.10-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1
ENV MPLCONFIGDIR=/tmp/matplotlib MPLBACKEND=Agg
WORKDIR /app
COPY requirements.txt requirements-lock.txt ./
RUN pip install --no-cache-dir -r requirements.txt \
    && groupadd --gid 10001 bot \
    && useradd --uid 10001 --gid bot --no-create-home bot \
    && mkdir /app/data && chown bot:bot /app/data
COPY kur_bot ./kur_bot
COPY scripts/*.py ./scripts/
USER bot
CMD ["python", "-m", "kur_bot"]
