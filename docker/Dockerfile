# Imagen de firma-offline.
#
# Sin Java: el motor es pyHanko, así que no hace falta el JRE de 80 MB que
# arrastra FirmaEC. La imagen no necesita red para funcionar — ese es
# justamente el punto — y se puede correr con `--network none`.

FROM python:3.12-slim

# Actualiza librerías del sistema base (incluyendo OpenSSL / libssl3 y ca-certificates)
# frente a advisories recientes (ej. CVE-2026-45447).
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*

# Las rutas apuntan a los volúmenes, no al directorio de la aplicación: dentro
# de la imagen no existen `certificados/` ni `salida/`, y sin esto el programa
# buscaría los .p12 donde no hay nada.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    FIRMA_ESTADO_DIR=/datos/estado \
    FIRMA_RAICES_DIR=/app/recursos/ca_ecuador \
    FIRMA_CRL_DIR=/datos/crl \
    FIRMA_CERTIFICADOS_DIR=/certificados \
    FIRMA_SALIDA_DIR=/salida

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py .
COPY firma_offline/ ./firma_offline/
COPY recursos/ ./recursos/

# El usuario no privilegiado es el default: este programa maneja claves
# privadas y no tiene ningún motivo para correr como root.
RUN useradd --create-home --uid 1000 firmante \
    && mkdir -p /datos/estado /datos/crl /entrada /salida \
    && chown -R firmante:firmante /datos /entrada /salida
USER firmante

VOLUME ["/datos", "/entrada", "/salida", "/certificados"]

EXPOSE 8091

ENTRYPOINT ["python", "main.py"]
CMD ["--help"]
