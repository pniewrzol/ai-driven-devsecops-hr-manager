# Keep builder and runtime on the same Python and Debian versions.
FROM python:3.12-slim-trixie@sha256:5e2bdb1b0d542d5039cffb8181c65930093949194a65c365dfb1b0fe13a4fa5b AS base

# Apply Debian security updates published after the base image was built.
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*

FROM base AS builder

# Skip pip update notices and avoid storing downloaded package caches.
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /build
# Copy dependencies first so application changes can reuse the install layer.
COPY requirements.txt .
# Install dependencies into a virtual environment that can be copied to runtime.
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install -r requirements.txt

# Start a fresh runtime image and reuse the dependencies built above.
FROM base AS runtime

# Use the virtual environment, disable bytecode files, and flush logs immediately.
# Default database and upload paths can be overridden with environment variables.
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HR_DATABASE_URL=sqlite:////app/instance/hr_leave.db \
    HR_UPLOAD_DIR=/app/uploads

WORKDIR /app
# Create a non-root account with fixed IDs and writable application data folders.
RUN groupadd --gid 10001 app \
    && useradd --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app \
    && mkdir -p /app/instance /app/uploads \
    && chown app:app /app/instance /app/uploads

# Bring installed dependencies and application source into the runtime image.
COPY --from=builder /opt/venv /opt/venv
COPY app/ ./app/

# Run the application with the restricted account created above.
USER 10001:10001
# Document the HTTP port; publish it with docker run -p when starting a container.
EXPOSE 8080

# Probe the local health endpoint; repeated failures mark the container unhealthy.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=3).close()"]

# Start one Uvicorn worker and accept connections on all container interfaces.
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080", "--workers", "1"]
