FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /srv

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

COPY shared/python /opt/brief-common
RUN pip install /opt/brief-common

COPY services/social-graph-service/requirements.txt ./requirements.txt
RUN pip install -r requirements.txt

COPY services/social-graph-service/ ./

RUN useradd --create-home --uid 10001 brief && chown -R brief:brief /srv
USER brief

EXPOSE 8000
CMD ["sh", "entrypoint.sh"]

