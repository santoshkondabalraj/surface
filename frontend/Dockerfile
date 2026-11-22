# Orbiter website (Next.js) for AKS.
# Build from the frontend folder:  docker build -t <registry>/orbiter-frontend:<tag> frontend
# Settings and secrets come from the orbiter-frontend-secrets Kubernetes secret at run time,
# never from .env files in the image (.dockerignore keeps them out).

# ---- Stage 1: install packages and build ----
FROM node:22-alpine AS build
WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .
RUN npm run build

# ---- Stage 2: run only the built server ----
FROM node:22-alpine AS runtime
WORKDIR /app

ENV NODE_ENV=production \
    PORT=3000 \
    HOSTNAME=0.0.0.0 \
    NEXT_TELEMETRY_DISABLED=1

# output: "standalone" in next.config.ts puts a minimal server in .next/standalone;
# static files and public/ are copied next to it
COPY --from=build --chown=node:node /app/.next/standalone ./
COPY --from=build --chown=node:node /app/.next/static ./.next/static
COPY --from=build --chown=node:node /app/public ./public

# The node image's built-in non-root user (uid 1000)
USER node

EXPOSE 3000
CMD ["node", "server.js"]
