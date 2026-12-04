FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HOME=/home/imporcon

WORKDIR /app

COPY requirements/ ./requirements/
RUN pip install --upgrade pip && pip install -r requirements/prod.txt

COPY . .

RUN addgroup --system imporcon \
    && adduser --system --home /home/imporcon --ingroup imporcon imporcon \
    && mkdir -p /home/imporcon /app/media /app/staticfiles /app/logs /app/models \
    && chmod +x /app/docker-entrypoint.sh \
    && chown -R imporcon:imporcon /home/imporcon /app

USER imporcon

EXPOSE 8000

ENTRYPOINT ["/app/docker-entrypoint.sh"]
