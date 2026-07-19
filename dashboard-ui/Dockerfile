# syntax=docker/dockerfile:1.7
# Build the Vite app, then serve the static bundle with nginx.
FROM node:20-alpine AS build
WORKDIR /app
COPY package.json ./
RUN npm install --no-audit --no-fund
COPY . .
# Build-time backend URL is only used by Vite's dev proxy; the production
# bundle uses relative /api paths served by nginx -> backend.
RUN npm run build

FROM nginx:1.27-alpine AS runtime
# SPA + API reverse proxy: serve the static bundle and proxy /api + /ws to the
# backend service so the browser never hits CORS.
RUN printf 'server {\n\
  listen 80;\n\
  root /usr/share/nginx/html;\n\
  index index.html;\n\
  location / { try_files $uri /index.html; }\n\
  location /api/ { proxy_pass http://backend:8000; proxy_set_header Host $host; }\n\
  location /ws/ { proxy_pass http://backend:8000; proxy_http_version 1.1;\n\
                  proxy_set_header Upgrade $http_upgrade; proxy_set_header Connection "upgrade"; }\n\
  location /health { proxy_pass http://backend:8000; }\n\
}\n' > /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD wget -qO- http://localhost/ >/dev/null || exit 1
