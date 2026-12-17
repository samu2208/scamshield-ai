FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv/scamshield
RUN apt-get update \
    && apt-get install -y --no-install-recommends fonts-dejavu-core ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --create-home scamshield
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
COPY ml ml
COPY migrations migrations
COPY run.py wsgi.py ./
RUN mkdir -p ml/artifacts ml/datasets ml/evaluation \
    && chown -R scamshield:scamshield ml
USER scamshield
EXPOSE 8000
HEALTHCHECK --interval=20s --timeout=5s --start-period=20s \
    CMD python -c "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/api/v1/health', timeout=4)"
CMD ["gunicorn", "--bind=0.0.0.0:8000", "--workers=2", "--threads=2", "--access-logfile=-", "--access-logformat=%(s)s %(m)s %(D)s", "wsgi:app"]
