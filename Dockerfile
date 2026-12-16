FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend backend
COPY frontend frontend
COPY data data
RUN useradd --create-home hydra && mkdir /state && chown hydra /state
ENV HYDRA_DB=/state/hydra.sqlite3
USER hydra
VOLUME ["/state"]
EXPOSE 8001
CMD ["python","-m","uvicorn","backend.api.main:app","--host","0.0.0.0","--port","8001"]
