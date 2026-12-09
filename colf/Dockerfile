ARG BUILD_FROM
FROM ${BUILD_FROM}

# Pacchetti Alpine precompilati: niente compilazione sul dispositivo
RUN apk add --no-cache python3 py3-flask py3-openpyxl py3-reportlab py3-pillow font-dejavu

COPY app /app
WORKDIR /app
ENV COLF_DATA=/data PORT=8099 PYTHONUNBUFFERED=1

CMD ["python3", "/app/server.py"]
