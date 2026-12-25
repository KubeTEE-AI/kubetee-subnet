# KubeTEE subnet-owner validator image.
# Build context is the REPO ROOT (docker build -f validator/Dockerfile .).
# The `subtensor/` submodule is NOT needed at build time -- it is the chain
# source reference; the Python SDK comes from the official PyPI release.
# Optional: --build-arg VERSION=1.1.6  (propagates to KUBETEE_VALIDATOR_VERSION
# and the BT-Validator-Version proxy header / User-Agent).
#
# Base image pinned by digest (multi-arch index: amd64 + arm64). Python 3.15
# is not usable yet: bittensor 11.3.12 declares Requires-Python <3.15 and
# ckzg 2.1.8 (via eth-account) ships no cp315 wheel. Move the tag and the
# digest together.
FROM python:3.14.11-slim-trixie@sha256:03d49e06b761277805c529646a538515c22d7b1e2240fc62b704b0e027a2ae2e AS base

ARG VERSION=1.7.2

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    KUBETEE_VALIDATOR_VERSION=${VERSION}

WORKDIR /app

# System deps first (rarely change, so cached at the bottom of the stack).
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl \
    && rm -rf /var/lib/apt/lists/* \
    && update-ca-certificates

# Official stable PyPI SDK. Keep the native core explicitly pinned together
# with the SDK so every architecture uses the same release pair; abi3 wheels
# cover AMD64 and ARM64 without a Rust source build. These two pins must equal
# pyproject.toml (validator/tests/test_version.py checks it): a Dependabot bump
# of pyproject.toml alone does not reach the image.
RUN pip install --no-cache-dir \
    "bittensor==11.3.16" \
    "bittensor-core==0.1.23" \
    "httpx>=0.27" \
    "prometheus-client>=0.20"

# Validator modules copied flat into /app (the directory is a flat unit of
# bare-import modules, not a package). Placed last so validator code changes
# invalidate only this layer + the user setup below.
COPY validator/*.py validator/suppliers.toml /app/

# Run as a non-root user (the validator handles a hotkey seed and bearer tokens
# in env; a container escape should not get root).
RUN useradd -r -m -d /home/kubetee -u 10001 -g nogroup kubetee \
    && mkdir -p /home/kubetee/.kubetee \
    && chown -R kubetee:nogroup /app /home/kubetee
USER kubetee

# Default command — deployments can override (e.g. with --env-file, ONCE, DRY_RUN).
CMD ["python", "validator.py"]
