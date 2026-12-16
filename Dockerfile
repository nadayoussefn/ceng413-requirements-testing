FROM python:3.12.12-slim

# Update operating system packages, OpenSSL and glibc.
# Fails the build if OpenSSL is older than 3.5.10-1~deb13u1
# (fixes CVE-2026-107494 and CVE-2026-124709), or if glibc
# (libc6, libc-bin) is older than 2.41-12+deb13u6 (fixes CVE-2026-136270),
# or if passwd / login.defs are older than 1:4.17.5-0+deb13u1 (fixes CVE-2026-150246).
RUN apt-get update && \
    apt-get upgrade -y && \
    apt-get install -y --only-upgrade \
        openssl \
        libssl3t64 \
        openssl-provider-legacy \
        libc6 \
        libc-bin \
        passwd \
        login.defs && \
    for pkg in openssl libssl3t64 openssl-provider-legacy; do \
        v="$(dpkg-query -W -f='${Version}' "$pkg" 2>/dev/null)"; \
        if [ -z "$v" ]; then echo "$pkg: not installed"; continue; fi; \
        echo "$pkg: $v"; \
        dpkg --compare-versions "$v" ge "3.5.10-1~deb13u1" || \
            { echo "ERROR: $pkg $v is older than 3.5.10-1~deb13u1"; exit 1; }; \
    done && \
    for pkg in libc6 libc-bin; do \
        v="$(dpkg-query -W -f='${Version}' "$pkg")"; \
        echo "$pkg: $v"; \
        dpkg --compare-versions "$v" ge "2.41-12+deb13u6" || \
            { echo "ERROR: $pkg $v is older than 2.41-12+deb13u6"; exit 1; }; \
    done && \
    for pkg in passwd login.defs; do \
        v="$(dpkg-query -W -f='${Version}' "$pkg")"; \
        echo "$pkg: $v"; \
        dpkg --compare-versions "$v" ge "1:4.17.5-0+deb13u1" || \
            { echo "ERROR: $pkg $v is older than 1:4.17.5-0+deb13u1"; exit 1; }; \
    done && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .

# Install Python dependencies, then remove pip: pip bundles an old
# setuptools 70.3.0 (CVE-2025-47273, CVE-2026-59890) and is not needed at runtime.
RUN python -m pip install --no-cache-dir --upgrade pip && \
    python -m pip install --no-cache-dir -r requirements.txt && \
    python -m pip install --no-cache-dir --upgrade ""setuptools==84.2.1"" && \
    python -c "import setuptools; print('setuptools:', setuptools.__version__)" && \
    python -m pip uninstall -y pip && \
    python -c "import flask, gunicorn; print('runtime OK')"

COPY . .

RUN useradd --create-home appuser
USER appuser

EXPOSE 8080

# 4 threads: a slow AI answer does not block other users; 120 s so it is never cut off.
CMD ["gunicorn", "--bind", "0.0.0.0:8080", "--threads", "4", "--timeout", "120", "app:app"]


