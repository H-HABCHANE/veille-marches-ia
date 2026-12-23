FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 HF_HOME=/cache
WORKDIR /app
RUN pip install --index-url https://download.pytorch.org/whl/cpu torch
# Dépendances d'abord : elles restent en cache quand seul le code change
COPY pyproject.toml ./
RUN mkdir -p src/veille && touch src/veille/__init__.py && pip install -e .
COPY src ./src
COPY config ./config
COPY sql ./sql
RUN useradd --uid 10001 --create-home app && mkdir /cache && chown 10001 /cache
USER 10001
EXPOSE 8000
CMD ["uvicorn", "veille.api:app", "--host", "0.0.0.0", "--port", "8000"]
