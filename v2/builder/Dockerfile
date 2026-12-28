# PDBMine v2 builder. DSSP 4 comes from Debian trixie (mkdssp 4.4.x).
FROM python:3.12-slim-trixie
RUN apt-get update && apt-get install -y --no-install-recommends dssp && rm -rf /var/lib/apt/lists/*
WORKDIR /opt/pdbmine
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt pytest==8.4.2 pandas==2.3.3
COPY pdbmine_build ./pdbmine_build
COPY tests ./tests
ENV PYTHONPATH=/opt/pdbmine
ENTRYPOINT ["python", "-m", "pdbmine_build"]
