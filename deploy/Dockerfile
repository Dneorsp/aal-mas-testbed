FROM docker.io/library/python:3.12-slim
RUN pip install --no-cache-dir "paho-mqtt==2.1.0" "psycopg[binary]==3.2.3"
WORKDIR /app
COPY tb /app/tb
ENV PYTHONUNBUFFERED=1
