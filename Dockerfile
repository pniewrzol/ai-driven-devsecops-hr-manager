# Keep builder and runtime on the same glibc-based Wolfi and Python versions.
FROM cgr.dev/chainguard/wolfi-base@sha256:1f6b749929164c3d9e7cad0289254f39b2ba51e1dddaeb0fa57532ea03f2db31 AS base

# Use maintained Python runtime and OS packages.
RUN apk upgrade --no-cache \
    && apk add --no-cache python-3.12 'sqlite-libs>=3.54.1' ca-certificates-bundle font-liberation tzdata \
        'openssl-4.0-libcrypto>=4.0.4-r0' 'openssl-4.0-libssl>=4.0.4-r0' \
        'glibc-2.44>=2.44-r34' 'glibc-2.44-locale-posix>=2.44-r34' \
        'ld-linux-2.44>=2.44-r34' 'libcrypt1-2.44>=2.44-r34'

FROM base AS builder

# Install the pip command only in the builder.
RUN apk add --no-cache py3.12-pip

# Skip pip update notices and avoid storing downloaded package caches.
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /build
# Copy dependencies first so application changes can reuse the install layer.
COPY requirements.txt .
# Install dependencies into a virtual environment that can be copied to runtime.
RUN python -m venv --without-pip /opt/venv \
    && python -m pip --python /opt/venv install -r requirements.txt

# Start a fresh runtime image and reuse the dependencies built above.
FROM base AS runtime

# Use the virtual environment, disable bytecode files, and flush logs immediately.
# Default database and upload paths can be overridden with environment variables.
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HR_UPLOAD_DIR=/app/uploads

WORKDIR /app
# Create a non-root account with fixed IDs and writable application data folders.
RUN addgroup -g 10001 app \
    && adduser -D -H -u 10001 -G app -s /sbin/nologin app \
    && mkdir -p /app/instance /app/uploads \
    && chown app:app /app/instance /app/uploads

# Bring installed dependencies and application source into the runtime image.
COPY --from=builder /opt/venv /opt/venv
COPY app/ ./app/
COPY alembic.ini ./alembic.ini
COPY migrations/ ./migrations/
COPY scripts/demo_people.py ./scripts/demo_people.py
COPY scripts/seed_hr_postgres_demo.py ./scripts/seed_hr_postgres_demo.py
COPY scripts/demo_sick_pdf.py ./scripts/demo_sick_pdf.py
COPY scripts/upgrade_demo_sick_attachments.py ./scripts/upgrade_demo_sick_attachments.py
COPY create_account.py ./create_account.py

# Run the application with the restricted account created above.
USER 10001:10001
# Document the HTTP port; publish it with docker run -p when starting a container.
EXPOSE 8080

# Probe the local health endpoint; repeated failures mark the container unhealthy.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=3).close()"]

# Start one Uvicorn worker and accept connections on all container interfaces.
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080", "--workers", "1"]
