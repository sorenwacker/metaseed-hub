# The hub with metaseed's unreleased main, to check the hub against the next
# metaseed release before it is cut (`make next`, docs/developer/contributing.md).
#
# Installed as production installs it (`uv sync --frozen`, then the migrations
# and uvicorn), with the metaseed wheels built from a metaseed checkout put over
# the locked metaseed. Nothing here is a deployment: the image runs on the
# developer's machine against the development stack (docker-compose.yml).
FROM python:3.12-slim

# The development stack listens on the host's localhost, and the sign-in issuer
# is http://localhost:7080 for the browser and the hub alike, so the container
# forwards its own localhost ports to the host instead of naming another host.
RUN apt-get update \
    && apt-get install -y --no-install-recommends socat \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.13.5 /uv /usr/local/bin/uv
ENV UV_PROJECT_ENVIRONMENT=/app/.venv \
    UV_LINK_MODE=copy \
    PATH=/app/.venv/bin:$PATH

WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project

# The version is read from git, which the image does not hold.
ARG HUB_VERSION
COPY src ./src
COPY alembic ./alembic
COPY alembic.ini ./
RUN SETUPTOOLS_SCM_PRETEND_VERSION="${HUB_VERSION}" uv pip install --no-deps .

# metaseed and its plugins as a release would publish them, built by `make next`.
COPY --from=wheels . /wheels
RUN uv pip install /wheels/*.whl

COPY docker/hub-next-start.sh /usr/local/bin/hub-next-start
CMD ["hub-next-start"]
