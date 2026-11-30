# 唯品会商品经营看板

## 当前状态

五页看板和查询接口已实现。驾驶舱、品类维护和单品负责人读飞书，商品经营和唯品分仓实物库存由后端直连数仓只读查询。拒退原因、前台可售及影刀补货待接入。原型文件 `唯品商品经营看板.html` 保存在原工作区。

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

### 业务预览

入口为 [唯品会业务预览](https://vip-operations.kktree.cn/cockpit)，发布目录为服务器上的 `/home/songbing/vip-operations-platform`。GitHub Actions 构建并核验 `linux/amd64` 镜像。服务器加载已核验的镜像，使用 [预览 Compose](deploy/compose.preview.yaml) 加入现有 Traefik 网络并注册唯品独立 HTTPS 路由。预览提供五个页面，数据接口返回接入状态。

`VIP_PREVIEW_IMAGE` 填本次构建提交对应的镜像标签。发布时用 `docker compose -f compose.preview.yaml --env-file .preview.env up -d --wait --no-build --pull never preview` 启动唯品服务。验收可信 HTTPS、五个页面及 `/api/v1/health`。需要撤回时，使用同一 Compose 和环境文件停止 `preview` 服务。

当前服务器运行目录为 `/home/songbing/vip-operations-platform/business-preview`。本次 GitHub Actions 未能启动，发布使用 [缓存镜像配置](deploy/compose.preview.cached.yaml)，只读挂载先前安装的锁定依赖和本次预览包。操作这一发布实例时，在上述目录执行 Compose，并依次传入 `-f compose.preview.yaml -f compose.preview.cached.yaml --env-file .preview.env`。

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

使用已登录的 `lark-cli` 在本机联调飞书日表、类目与负责人。启动 API 时设置以下变量。

```bash
VIP_FEISHU_IDENTITY=user \
VIP_FEISHU_BASE_TOKEN=NpKMbYYRFaPFL7s9xa9cNQr9n2L \
VIP_FEISHU_TABLE_ID=tbldBMIObdhfG2N0 \
VIP_FEISHU_CATEGORY_TABLE_ID=tblFafL3rvlUgoOv \
VIP_FEISHU_OWNER_TABLE_ID=tblvZHJGxwvForpI \
uv run --locked --python 3.12 uvicorn app.main:app --reload
```

API 端口变更时，在启动 Vite 时设置 `VIP_API_PROXY_TARGET=http://127.0.0.1:实际端口`。正式运行使用具备多维表只读权限的应用身份，本地联调使用个人飞书授权。

数仓直连在启动 API 时设置 `VIP_WAREHOUSE_CONFIG`，指向私有 JSON 配置文件。字段为 `host`、`port`、`database`、`user`、`password`，可选 `ssl_ca`。本地配置放在 Git 忽略的 `local-data/`，权限为 `0600`，连接账号仅授予 `SELECT`。查询方式见[运营页只读取数](docs/architecture.md#运营页只读取数)。

从仓库根目录执行验证。

```bash
uv run --project apps/api --locked --python 3.12 pytest -q apps/api/tests
npm --prefix apps/web run build
```

| 项目 | 说明 |
| --- | --- |
| 环境配置 | 默认 Compose 用于验证骨架。真数据联调使用上面的本地配置和飞书只读授权。 |
| 部署 | 驾驶舱通过验收后先发布测试环境，核对服务健康、登录权限和页面数据日期。生产地址、发布及回退命令在部署验证后补录。 |
| 排查 | 请求 `/api/v1/health` 检查 API。Compose 启动时可运行 `docker compose -f deploy/compose.yaml logs api web` 查看日志。 |
