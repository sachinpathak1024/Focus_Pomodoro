FROM python:3.13-alpine
WORKDIR /app
RUN apk add --no-cache tzdata
COPY app.py .
ENV PYTHONUNBUFFERED=1 DATA_FILE=/data/state.json PORT=8000
VOLUME /data
HEALTHCHECK CMD wget -qO- http://127.0.0.1:8000/api/health >/dev/null || exit 1
CMD ["python", "app.py"]
