# Minimal, reproducible image. The default command runs the full demo on the
# deterministic mock backend -- no GPU, no model, no network required.
FROM python:3.12-slim

WORKDIR /app

# Install dependencies first for better layer caching.
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir ".[plot,backends]"

# Bring in the rest (tests, scripts, Makefile) for `docker compose run waib test`.
COPY . .
RUN mkdir -p results

ENTRYPOINT ["waib"]
CMD ["demo"]
