FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml /app/pyproject.toml
COPY strategy_engine /app/strategy_engine
RUN pip install --no-cache-dir --upgrade pip
ENTRYPOINT ["python", "-m", "strategy_engine"]
