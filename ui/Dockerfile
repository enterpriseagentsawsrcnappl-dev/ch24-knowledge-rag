FROM node:22-alpine

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .
RUN npm run build

# The API service is reached over the compose network. Locally, `npm run dev` proxies to localhost:19024.
ENV API_PROXY_TARGET=http://api:8000
EXPOSE 18024

CMD ["npx", "vite", "preview", "--host", "0.0.0.0", "--port", "18024"]
