# Builder image
FROM python:3.14-slim AS builder

ENV PATH "/app/scripts:${PATH}"
ENV PYTHONPATH "${PYTHONPATH}:/app"
ENV PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy

WORKDIR /app
ADD . /app

# Run the bot as an unprivileged user; the final image inherits this account.
RUN groupadd --gid 1001 app \
    && useradd --uid 1001 --gid 1001 --home-dir /app --no-create-home \
        --shell /usr/sbin/nologin app

# Install project dependencies
COPY --from=ghcr.io/astral-sh/uv:0.5.7 /uv /uvx /bin/
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --no-install-project --no-dev

# Final image
FROM builder AS final
COPY --from=builder --chown=app:app /app /app
ENV PATH="/app/.venv/bin:$PATH"
RUN chmod +x scripts/*
USER app
