FROM python:3.12-slim AS builder
RUN pip install uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
RUN uv pip install -e .

FROM python:3.12-slim
WORKDIR /workspace
COPY --from=builder /app/.venv /workspace/.venv
COPY codemate/ /workspace/codemate/
ENV PATH="/workspace/.venv/bin:$PATH"
ENV PYTHONUNBUFFERED=1
ENTRYPOINT ["python", "-m", "codemate"]
CMD ["--help"]
