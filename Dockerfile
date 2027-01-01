# Docker image for the Render deployment; local Django workflow stays unchanged.
FROM tailscale/tailscale:stable AS tailscale
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates socat tini \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system easywallet \
    && useradd --system --gid easywallet --create-home easywallet

COPY --from=tailscale /usr/local/bin/tailscale /usr/local/bin/tailscale
COPY --from=tailscale /usr/local/bin/tailscaled /usr/local/bin/tailscaled

COPY requirements.txt requirements-render.txt ./
RUN pip install -r requirements-render.txt
COPY . .
# Collect only application static assets at build time; never contact the production DB.
RUN PRODUCTION=0 DEBUG=0 DJANGO_SETTINGS_MODULE=config.settings \
    python manage.py collectstatic --noinput \
    && chmod 755 /app/start.sh /app/deploy/tailscale-db-proxy.sh \
    && install -d -o easywallet -g easywallet -m 0700 /app/media

USER easywallet
EXPOSE 10000
ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["/app/start.sh"]
