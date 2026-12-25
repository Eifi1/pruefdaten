# Abbild der Oberfläche: bauen mit Node, ausliefern mit nginx. Gebaut wird aus dem Ordner
# oberflaeche. Anfragen an /api reicht nginx an die Schnittstelle weiter.
#   docker build -f infra/oberflaeche.Dockerfile -t pruefdaten-oberflaeche oberflaeche
FROM node:26-alpine AS bau
WORKDIR /app
COPY package.json package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci
COPY . .
RUN npm run build

FROM nginx:1.31-alpine
COPY --from=bau /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
