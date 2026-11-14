FROM python:3.13-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

COPY pyproject.toml README.md ./
COPY koba_genesis ./koba_genesis

RUN python -m pip install --no-cache-dir --upgrade pip

EXPOSE 8787
ENTRYPOINT ["python", "-m", "koba_genesis"]
CMD ["demo", "--ticks", "24", "--out", "/app/output/genesis_demo"]
