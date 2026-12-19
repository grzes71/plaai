FROM node:22-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

FROM node:22-alpine AS build
WORKDIR /app
# Rewrites are resolved at build time, so the backend address is a build argument.
ARG BACKEND_URL=http://backend:8000
ENV NEXT_TELEMETRY_DISABLED=1 BACKEND_URL=$BACKEND_URL
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build

FROM node:22-alpine AS runtime
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
RUN addgroup -S plaai && adduser -S plaai -G plaai
COPY --from=build --chown=plaai:plaai /app/.next/standalone ./
COPY --from=build --chown=plaai:plaai /app/.next/static ./.next/static
USER plaai
EXPOSE 3000
CMD ["node", "server.js"]
