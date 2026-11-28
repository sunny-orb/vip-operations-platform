# 唯品会商品经营看板

## 当前状态

React 前端和 FastAPI 后端已搭建。五页路由可访问，驾驶舱可按日期调用 API，业务数据接入待完成。原型文件 `唯品商品经营看板.html` 保存在原工作区。

## 项目文档

| 文档 | 内容 |
| --- | --- |
| [需求规格](docs/requirements.md) | 五页功能、取数、计算和验收 |
| [技术设计](docs/architecture.md) | 应用架构、数据更新和部署设计 |
| [实施计划](TODO.md) | 开发任务、依赖和进度 |
| [维护规则](CLAUDE.md) | 项目协作与文档更新规则 |

## 运行与部署

### Docker Compose

在仓库根目录运行，打开 [http://127.0.0.1:8080](http://127.0.0.1:8080)。

```bash
docker compose -f deploy/compose.yaml up --build -d --wait
```

可用 `VIP_WEB_PORT` 更改本地端口。停止服务使用 `docker compose -f deploy/compose.yaml down`。

### 本地开发

需要 Node.js 24、Python 3.12 和 `uv`。在两个终端运行 API 和前端，打开 [http://127.0.0.1:5173](http://127.0.0.1:5173)。

```bash
cd apps/api
uv run --locked --python 3.12 uvicorn app.main:app --reload
```

```bash
cd apps/web
npm ci
npm run dev
```

从仓库根目录执行验证。

```bash
uv run --project apps/api --locked --python 3.12 pytest -q apps/api/tests
npm --prefix apps/web run build
```

| 项目 | 说明 |
| --- | --- |
| 环境配置 | 当前骨架可直接启动。接飞书日表和数仓时补服务端只读配置。 |
| 部署 | 驾驶舱通过验收后先发布测试环境，核对服务健康、登录权限和页面数据日期。生产地址、发布及回退命令在部署验证后补录。 |
| 排查 | 请求 `/api/v1/health` 检查 API。Compose 启动时可运行 `docker compose -f deploy/compose.yaml logs api web` 查看日志。 |
