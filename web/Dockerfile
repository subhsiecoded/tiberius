FROM node:22-alpine

WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build && chown -R node:node /app/.next

ENV NODE_ENV=production
ENV HOSTNAME=0.0.0.0
# Drop root: the official image ships an unprivileged `node` user.
USER node
EXPOSE 3000
CMD ["npm", "run", "start"]
