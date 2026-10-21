# Multi-stage Dockerfile for Orbiter MCP Server
# Optimized for AKS deployment with volume mounts

FROM python:3.11-slim as base

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

# ============================================================================
# STAGE 1: Build dependencies
# ============================================================================

FROM base as builder

# Copy requirements (build context is the repo root, so the path includes mcp_server/)
COPY mcp_server/requirements.txt .

# Create a virtual environment outside any user's home directory so that
# every user (including the non-root appuser) can read it
RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH

RUN pip install --no-cache-dir -r requirements.txt

# ============================================================================
# STAGE 2: Runtime
# ============================================================================

FROM base as runtime

# Copy the virtual environment from builder (world-readable under /opt)
COPY --from=builder /opt/venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH

# Application modules import each other as top-level packages (tools.*, api.*, config)
ENV PYTHONPATH=/app/mcp_server

# Copy application code
COPY mcp_server/ /app/mcp_server/

# Copy containerized data files (schemas, skill chunks)
# These are included in the image and don't require mounts
COPY mcp_server/data/xsd_schemas /app/data/xsd_schemas

# Create application user (security best practice)
RUN useradd -m -u 1000 appuser && \
    chown -R appuser:appuser /app

USER appuser

# ============================================================================
# ENVIRONMENT CONFIGURATION
# ============================================================================

# Default paths (can be overridden at runtime)
ENV SCHEMA_DATA_DIR=/app/data/xsd_schemas
ENV IBM_XAPIDOCS_DIR=/mnt/xapidocs
ENV MCP_HOST=0.0.0.0
ENV MCP_PORT=8001
ENV LOG_LEVEL=INFO

# Python configuration
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

# ============================================================================
# HEALTH CHECK
# ============================================================================

HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8001/health || exit 1

# ============================================================================
# EXPOSE & ENTRYPOINT
# ============================================================================

EXPOSE 8001

# Start MCP server
CMD ["python", "-m", "uvicorn", \
     "mcp_server.server:app", \
     "--host", "0.0.0.0", \
     "--port", "8001", \
     "--log-level", "info"]