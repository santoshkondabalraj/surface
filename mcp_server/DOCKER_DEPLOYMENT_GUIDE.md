# Container & AKS Deployment Guide

> **Container runtime: Podman.** Docker is not permitted in this organization, so all
> local commands below use `podman`. The Dockerfile, compose file and AKS manifest are
> the same for both; only the runtime commands differ. Docker commands are kept for
> reference only.

## Quick Start

### 0. One-Time Podman Setup (Windows)

```powershell
# Create and start the Linux VM that runs containers
podman machine init
podman machine start

# Confirm the machine is running
podman machine list
```

**Drive sharing:** the IBM XSD docs are mounted from `C:\Users\SKumar01\Plantrix\xapidocs`.
That path is under your user profile, which Podman shares with its VM by default, so no extra
setup should be needed. Verify before the first `up`:

```powershell
podman run --rm -v "C:/Users/SKumar01/Plantrix/xapidocs:/mnt/xapidocs:ro" alpine ls /mnt/xapidocs/api_javadocs/XSD/HTML
```

If this lists files, the mount works. If it fails, check the machine configuration with
`podman machine inspect` and make sure the folder's drive is shared with the VM.

### 1. Local Development with Podman Compose

Run from `mcp_server/`:

```powershell
# Build and start
podman compose up -d

# Check logs
podman compose logs -f mcp-server

# Stop
podman compose down
```

`podman compose` needs a compose provider installed (either Docker's `docker-compose`
binary or `podman-compose`). Confirm which one your environment uses with `podman compose version`.

### 2. Build Container Image

Run from the **repo root** (`surface/`), because the build context is the whole repo:

```powershell
# Build (--format docker keeps the Dockerfile HEALTHCHECK, which OCI format drops)
podman build --format docker -f mcp_server/Dockerfile -t myregistry.azurecr.io/orbiter-mcp:latest .

# Log in to Azure Container Registry, then push
podman login myregistry.azurecr.io
podman push myregistry.azurecr.io/orbiter-mcp:latest
```

<details>
<summary>Docker equivalents (reference only, not permitted here)</summary>

```bash
docker compose up -d
docker build -f mcp_server/Dockerfile -t myregistry.azurecr.io/orbiter-mcp:latest .
docker push myregistry.azurecr.io/orbiter-mcp:latest
```

</details>

---

## What Changed: Containerization Updates

### Files Modified

| File | Change | Reason |
|------|--------|--------|
| `mcp_server/config.py` | Added path configuration | Centralize all paths for Docker/AKS |
| `mcp_server/tools/schema_cache.py` | Use config paths | Remove hardcoded D:/Tastemaker_bot paths |
| `mcp_server/tools/ue_schemas.py` | Use config paths | Remove hardcoded D:/opt/IBM paths |
| `mcp_server/tools/event_templates.py` | Use config paths | Remove hardcoded D:/opt/IBM paths |
| `mcp_server/tools/sterling_columns.py` | Use config paths | Remove hardcoded D:/Tastemaker_bot paths |

### Files Created

| File | Purpose |
|------|---------|
| `Dockerfile` | Multi-stage Docker build |
| `docker-compose.yml` | Local development orchestration |
| `aks-deployment.yaml` | AKS Kubernetes manifests |
| `DOCKER_DEPLOYMENT_GUIDE.md` | This file |

---

## Configuration

All paths are now environment-based:

### Containerized Data (In Image)

```env
SCHEMA_DATA_DIR=/app/data/xsd_schemas
  └─ api_schemas.json
  └─ xml_examples.json
  └─ skill_chunks_all.json
```

### Mounted Volumes (External)

```env
IBM_XAPIDOCS_DIR=/mnt/xapidocs
  └─ api_javadocs/XSD/HTML (UE schemas)
  └─ api_javadocs/XSD (event templates)
  └─ ERD/.claude/skills (skill files)
```

### Override at Runtime

```bash
# Podman run
podman run -e SCHEMA_DATA_DIR=/data/schemas -e IBM_XAPIDOCS_DIR=/mnt/xsd ...

# Kubernetes (in aks-deployment.yaml)
env:
  - name: SCHEMA_DATA_DIR
    value: /app/data/xsd_schemas
```

---

## Docker Image Contents

```
myregistry.azurecr.io/orbiter-mcp:latest
├── /app/mcp_server/            (application code)
├── /app/data/xsd_schemas/      (containerized data)
│   ├── api_schemas.json        (358 API schemas)
│   ├── xml_examples.json
│   └── skill_chunks_all.json
└── /root/.local/               (Python dependencies)
```

**Image Size:** ~200-250 MB compressed

---

## Local Development Setup

### Prerequisites

- Podman installed, with a running `podman machine` (see Quick Start, step 0)
- A compose provider for `podman compose` (see Quick Start, step 1)
- IBM XSD docs copied to `C:\Users\SKumar01\Plantrix\xapidocs`

### Step 1: Verify Paths

```powershell
# Check that local paths exist
dir C:\Users\SKumar01\Plantrix\xapidocs\api_javadocs\XSD\HTML
dir C:\Users\SKumar01\Plantrix\surface\mcp_server\data\xsd_schemas
```

### Step 2: Start with Podman Compose

```powershell
cd C:\Users\SKumar01\Plantrix\surface\mcp_server
podman compose up -d
```

### Step 3: Test MCP Server

```powershell
# Check health
curl http://localhost:8001/health

# View logs
podman compose logs -f mcp-server
```

### Step 4: Stop

```powershell
podman compose down
```

---

## AKS Deployment

### Prerequisites

1. **AKS Cluster** running
2. **Azure Container Registry (ACR)** configured
3. **Azure Storage Account** with File Share for XSD files
4. **kubectl** configured

### Step 1: Create Azure Resources

```bash
# Create storage secret for File Share authentication
kubectl create secret generic azure-storage-secret \
  --from-literal=azurestorageaccountname=mystorageaccount \
  --from-literal=azurestorageaccountkey=STORAGE_KEY \
  -n orbiter

# Create database secret
kubectl create secret generic orbiter-secrets \
  --from-literal=database-url='postgresql://user:pass@db-host/orbiter' \
  -n orbiter
```

### Step 2: Push Image to ACR

```bash
# Build and push
podman build --format docker -f mcp_server/Dockerfile -t myregistry.azurecr.io/orbiter-mcp:latest .   # from repo root
podman login myregistry.azurecr.io
podman push myregistry.azurecr.io/orbiter-mcp:latest

# Configure ACR access in AKS (if not already done)
az aks update --resource-group myResourceGroup \
  --name myAKSCluster \
  --attach-acr myregistry
```

### Step 3: Deploy to AKS

```bash
# Create namespace
kubectl create namespace orbiter

# Apply deployment
kubectl apply -f aks-deployment.yaml

# Check status
kubectl get pods -n orbiter
kubectl logs -f deployment/orbiter-mcp-server -n orbiter
```

### Step 4: Expose Service

```bash
# Get external IP
kubectl get service orbiter-mcp-service -n orbiter

# Access MCP server
curl http://<EXTERNAL_IP>:8001/health
```

---

## Troubleshooting

### Podman Compose Issues

**Volume mount not found or empty inside the container:**
```powershell
# Check the folder exists on Windows
dir C:\Users\SKumar01\Plantrix\xapidocs

# Check the VM can see it (should list files)
podman run --rm -v "C:/Users/SKumar01/Plantrix/xapidocs:/mnt/xapidocs:ro" alpine ls /mnt/xapidocs

# If the path is correct, update the source in docker-compose.yml
```

**Podman machine not running:**
```powershell
podman machine start
podman machine list
```

**Port already in use:**
```powershell
# Change port in docker-compose.yml
ports:
  - "8002:8001"  # Host:Container
```

### AKS Issues

**Pod stuck in Pending:**
```bash
kubectl describe pod orbiter-mcp-server-xxx -n orbiter

# Check storage claims
kubectl get pvc -n orbiter
```

**Volume mount failed:**
```bash
# Verify storage secret
kubectl get secret azure-storage-secret -n orbiter

# Verify PVC status
kubectl describe pvc xapidocs-pvc -n orbiter
```

**Pod crashing:**
```bash
# Check logs
kubectl logs -f deployment/orbiter-mcp-server -n orbiter

# Check config paths
kubectl exec -it deployment/orbiter-mcp-server -n orbiter -- \
  python -c "from config import AppConfig; AppConfig.print_config()"
```

---

## Path Mapping Reference

| Environment | SCHEMA_DATA_DIR | IBM_XAPIDOCS_DIR |
|---|---|---|
| **Local Dev (Podman)** | `/app/data/xsd_schemas` (in image) | `C:/Users/SKumar01/Plantrix/xapidocs` → `/mnt/xapidocs` |
| **Podman Compose** | `/app/data/xsd_schemas` | `/mnt/xapidocs` |
| **AKS** | `/app/data/xsd_schemas` | `/mnt/xapidocs` |

---

## Production Checklist

- [ ] Image pushed to ACR
- [ ] Database secret configured
- [ ] Storage account created with xapidocs share
- [ ] Storage secret created
- [ ] Namespace created
- [ ] Deployment applied
- [ ] Service exposed
- [ ] Health checks passing
- [ ] Logs reviewed
- [ ] Database connectivity verified

---

## Next Steps

1. **Configure Ingress** (if needed)
   - Set up Azure Application Gateway or Nginx Ingress
   - Route traffic to orbiter-mcp-service

2. **Auto-scaling** (optional)
   ```yaml
   apiVersion: autoscaling/v2
   kind: HorizontalPodAutoscaler
   metadata:
     name: orbiter-mcp-hpa
     namespace: orbiter
   spec:
     scaleTargetRef:
       apiVersion: apps/v1
       kind: Deployment
       name: orbiter-mcp-server
     minReplicas: 2
     maxReplicas: 10
     metrics:
       - type: Resource
         resource:
           name: cpu
           target:
             type: Utilization
             averageUtilization: 70
   ```

3. **Monitoring & Logging**
   - Configure Azure Monitor
   - Set up alerting

4. **CI/CD Pipeline**
   - Automate Podman build and push
   - Automated AKS deployment on new images

---

## Support

For issues or questions:
1. Check logs: `podman compose logs` or `kubectl logs`
2. Verify configuration: paths, secrets, volumes
3. Check system resources: disk space, memory