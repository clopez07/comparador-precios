FROM node:22-alpine

WORKDIR /app

# Primero las dependencias (así Docker guarda esta capa y reconstruye más rápido)
COPY package.json package-lock.json ./
RUN npm ci --omit=dev

COPY src ./src
COPY public ./public

ENV NODE_ENV=production \
    PORT=3000

# No correr como administrador dentro del contenedor
USER node

EXPOSE 3000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
  CMD wget -qO- http://127.0.0.1:3000/health >/dev/null 2>&1 || exit 1

CMD ["node", "src/server.js"]
