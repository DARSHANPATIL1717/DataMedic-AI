FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
WORKDIR /srv
COPY requirements.lock .
RUN pip install --no-cache-dir --only-binary=:all: --no-deps -r requirements.lock && pip check
COPY *.py ./
COPY public ./public
USER 10001:10001
CMD ["python","-m","uvicorn","main:app","--host","0.0.0.0","--port","8000","--no-access-log","--no-server-header","--no-proxy-headers","--limit-concurrency","48","--timeout-keep-alive","5"]
