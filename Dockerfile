FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --create-home checker \
    && chown checker:checker /app
COPY --chown=checker:checker . .
USER checker
CMD ["python", "-m", "scripts.serve"]
