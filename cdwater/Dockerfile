FROM ghcr.io/astral-sh/uv:python3.12-trixie-slim@sha256:fd279291e8bc9a27f105c097ecb4827625ef874b142a214bad13304dbeaaab91
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 \
    NUMEXPR_NUM_THREADS=1 HOME=/tmp
WORKDIR /opt/cdwater
COPY requirements.txt ./
RUN set -eu; \
    sed -i 's|http://deb.debian.org/|https://deb.debian.org/|g' /etc/apt/sources.list.d/debian.sources; \
    apt-get -o Acquire::Retries=2 update -qq; \
    apt-get install -y --no-install-recommends libgomp1 libstdc++6; \
    rm -rf /var/lib/apt/lists/*; \
    python -m pip install --disable-pip-version-check --no-cache-dir --only-binary=:all: --timeout 45 -r requirements.txt; \
    python -m pip check; \
    python -c "import ddddocr, onnxruntime, cv2"
COPY server.py bootstrap.py LICENSE ./
COPY integration ./integration
HEALTHCHECK --interval=60s --timeout=5s --start-period=45s --retries=3 \
    CMD ["python","-c","import json,urllib.request as u; assert json.load(u.urlopen('http://127.0.0.1:18420/health',timeout=3))['status']=='ok'"]
ENTRYPOINT ["python","-I","-B","-u","/opt/cdwater/bootstrap.py"]
