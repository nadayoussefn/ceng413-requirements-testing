
FROM python:3.12.12-slim

# Update operating system packages and OpenSSL
RUN apt-get update && \
    apt-get upgrade -y && \
    apt-get install -y --only-upgrade \
        openssl \
        libssl3t64 \
        openssl-provider-legacy && \
    dpkg-query -W -f='${Version}\n' libssl3t64 && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .

# Upgrade pip and install Python dependencies
RUN python -m pip install --no-cache-dir --upgrade pip && \
    python -m pip install --no-cache-dir -r requirements.txt && \
    python -m pip install --no-cache-dir --upgrade "setuptools>=83.0.0" && \
    python -c "import setuptools; print('setuptools:', setuptools.__version__)"

COPY . .

RUN useradd --create-home appuser
USER appuser

EXPOSE 8080

CMD ["gunicorn", "--bind", "0.0.0.0:8080", "app:app"]


