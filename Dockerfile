FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOME=/state \
    HYDRA_DB=/state/hydra.sqlite3 HYDRA_LIMITS=1 HYDRA_REPORT_WRITES=0 HYDRA_DOCS=0
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY backend backend
COPY frontend frontend
COPY data/roads/madhapur_drive.graphml data/roads/madhapur_roads.osm data/roads/
COPY data/history/ghmc_sites.csv data/history/hotspot_reviews.csv data/history/
COPY data/hazards/hazard_reports.csv data/hazards/
RUN useradd --uid 10001 --home-dir /state --create-home hydra && chown hydra:hydra /state
USER hydra
VOLUME ["/state"]
EXPOSE 8001
HEALTHCHECK --interval=15s --timeout=5s --start-period=90s --retries=3 CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8001/health', timeout=4).close()"]
CMD ["python","-m","uvicorn","backend.api.main:app","--host","0.0.0.0","--port","8001","--workers","1","--no-access-log","--no-proxy-headers","--no-server-header"]
