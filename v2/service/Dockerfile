# PDBMine v2 query service. MMseqs2 (target similarity search) comes from Debian trixie.
FROM python:3.12-slim-trixie
RUN apt-get update && apt-get install -y --no-install-recommends mmseqs2 && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 10001 --create-home pdbmine && install -d -o pdbmine /data/results
WORKDIR /opt/pdbmine
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && pip uninstall -y -q pip
COPY pdbmine_service ./pdbmine_service
ENV PYTHONPATH=/opt/pdbmine PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER pdbmine
EXPOSE 8077
HEALTHCHECK --interval=30s --timeout=5s --start-period=180s \
    CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8077/healthz', timeout=4)"]
ENTRYPOINT ["python", "-m", "pdbmine_service"]
CMD ["serve"]
