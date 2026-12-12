FROM python:3.12-slim

# Hosted settings: the disk cache is off on the public server (see README).
ENV FUNDFIT_HOSTED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app
COPY requirements.txt ./
RUN pip install -r requirements.txt

COPY app.py ./
COPY fundfit/ ./fundfit/
COPY samples/ ./samples/
COPY .streamlit/ ./.streamlit/

RUN useradd --create-home --uid 10001 fundfit && mkdir -p /app/traces && chown -R fundfit /app
USER fundfit

EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
  CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8501/_stcore/health', timeout=4)" || exit 1

CMD ["streamlit", "run", "app.py"]
