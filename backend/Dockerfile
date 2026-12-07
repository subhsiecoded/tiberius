FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Run as an unprivileged user: a compromised process cannot modify the
# installed code or the system. Only ./data (the AI model) is writable.
RUN useradd --system --uid 10001 --home-dir /app tiberius \
    && mkdir -p /app/data && chown tiberius:tiberius /app/data
COPY --chown=root:root app ./app
# The market-trained model and whole-market snapshot ship with the image.
COPY --chown=root:root models ./models

USER tiberius
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--no-server-header"]
