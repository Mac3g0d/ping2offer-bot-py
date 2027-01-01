FROM python:3.14-slim-bookworm
COPY --from=ghcr.io/astral-sh/uv:0.14 /uv /bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-cache --compile-bytecode
COPY migrations/ ./migrations/
COPY src/ ./src/
RUN chmod -R a+rX pyproject.toml migrations src && install -d -o nobody -g nogroup -m 700 data
USER nobody
CMD [".venv/bin/python", "src/cli.py", "run"]
