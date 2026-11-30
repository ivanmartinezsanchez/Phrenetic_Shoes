# syntax=docker/dockerfile:1
FROM python:3.12.10-slim-bookworm@sha256:fd95fa221297a88e1cf49c55ec1828edd7c5a428187e67b5d1805692d11588db AS wheels
WORKDIR /build
COPY requirements.txt .
RUN python -m pip wheel --disable-pip-version-check --wheel-dir /wheels -r requirements.txt

FROM python:3.12.10-slim-bookworm@sha256:fd95fa221297a88e1cf49c55ec1828edd7c5a428187e67b5d1805692d11588db
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /srv/phrenetic
COPY requirements.txt .
RUN --mount=from=wheels,source=/wheels,target=/wheels python -m pip install --no-index --find-links=/wheels -r requirements.txt \
    && groupadd --gid 10001 phrenetic && useradd --uid 10001 --gid 10001 --no-create-home phrenetic
COPY app/ app/
COPY frontend/ frontend/
COPY database/ database/
USER 10001:10001
EXPOSE 8000
ENTRYPOINT ["python", "-m", "app.container_entrypoint"]
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--ws-max-size", "4096"]
