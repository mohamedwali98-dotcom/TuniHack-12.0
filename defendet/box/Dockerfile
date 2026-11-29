# Sealed box: rebuilds pickle model files into safetensors. Owner: Wali. See defendet/box/CLAUDE.md.
#   docker build -t defendet-box defendet/box
FROM python:3.11-slim

RUN pip install --no-cache-dir torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir safetensors==0.8.0 numpy==2.4.6

COPY rebuild.py /box/rebuild.py
ENV HOME=/tmp PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 65534:65534
