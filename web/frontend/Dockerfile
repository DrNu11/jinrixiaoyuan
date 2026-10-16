# 前端：构建产物交给 Caddy 托管，故只做静态导出
FROM node:20-alpine AS build
WORKDIR /app
COPY package.json ./
RUN npm install --no-audit --no-fund
COPY . .
RUN npm run build

# 运行阶段：把构建产物拷进命名卷挂载点，然后退出
FROM alpine:3.20
COPY --from=build /app/dist /dist
CMD ["sh", "-c", "cp -r /dist/. /srv/ && echo 'frontend assets ready'"]
