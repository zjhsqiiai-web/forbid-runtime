# ============================================================
# Stage 1: Builder (compiles Rust/C wheels — thrown away after)
# ============================================================
FROM python:3.13-slim AS builder

ENV DEBIAN_FRONTEND=noninteractive \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    SODIUM_INSTALL=system

RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    rustc \
    cargo \
    libopus0 \
    libsodium23 \
    libsodium-dev \
    libffi-dev \
    python3-dev \
    build-essential \
    pkg-config \
    && rm -rf /var/lib/apt/lists/*

# Install everything into one portable venv
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

WORKDIR /build
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && pip install --no-cache-dir --no-deps "discord-native-voice>=0.1.1"

# Save requirements.txt hash so boot.py detects future edits
RUN python -c "import hashlib, pathlib; pathlib.Path('/tmp/.req_hash').write_text(hashlib.sha256(pathlib.Path('requirements.txt').read_bytes().replace(b'\r\n', b'\n').strip()).hexdigest())"


# ============================================================
# Stage 2: Slim Runtime (no Rust, GCC, or git — tiny & fast)
# ============================================================
FROM python:3.13-slim

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PYTHONWARNINGS=ignore \
    SODIUM_INSTALL=system \
    PATH="/opt/venv/bin:$PATH"

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libopus0 \
    libsodium23 \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /opt/venv /opt/venv
COPY --from=builder /tmp/.req_hash /app/.req_hash

WORKDIR /app
COPY boot.py .

CMD ["python", "boot.py"]
