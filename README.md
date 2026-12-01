# 唯品会商品经营看板

## 当前状态

五页看板和查询接口已实现。驾驶舱日表读飞书；品类、负责人、商品经营、实物库存、前台可售及拒退原因只读数仓。影刀补货待接入。原型文件 `唯品商品经营看板.html` 保存在原工作区。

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
VIP_FEISHU_SYNC_TIME=08:10 \
VIP_WAREHOUSE_DIMENSIONS=1 \
VIP_OPERATIONS_SYNC=1 \
VIP_WPH_RPA_READ=1 \
uv run --locked --python 3.12 uvicorn app.main:app --reload
```

API 端口变更时，在启动 Vite 时设置 `VIP_API_PROXY_TARGET=http://127.0.0.1:实际端口`。正式运行使用具备多维表只读权限的应用身份，本地联调使用个人飞书授权。

`VIP_FEISHU_SYNC_TIME` 与 `VIP_OPERATIONS_SYNC=1` 启用本地定时取数，由单个 API 进程在启动时和计划时间读取已配置来源。五页页头的「数据更新」展示实际业务日期、最近同步、下次执行和状态。北京时间每日 08:00 拉类目、08:05 拉分款、08:10 拉经营日表、08:20 拉聚水潭库存。经营日表先按 08:10 试行，上游到数时点待核。商品经营近期约 09:00 更新，本地 09:10 拉取。日表、商品经营和库存时间可分别用 `VIP_FEISHU_SYNC_TIME`、`VIP_SALES_SYNC_TIME`、`VIP_STOCK_SYNC_TIME` 配置。

数仓直连在启动 API 时设置 `VIP_WAREHOUSE_CONFIG`，指向私有 JSON 配置文件。字段为 `host`、`port`、`database`、`user`、`password`，可选 `ssl_ca`。本地配置放在 Git 忽略的 `local-data/`，权限为 `0600`，连接账号仅授予 `SELECT`。查询方式见[运营页只读取数](docs/architecture.md#运营页只读取数)。

`VIP_WAREHOUSE_DIMENSIONS=1` 从数仓只读类目和负责人映射表。两张表由飞书同步入仓，类目冲突款显示「未归类」。

`VIP_WPH_RPA_READ=1` 启用商品常态及拒退 BWD。相关 ODS 每天 10:00、16:00 调度，本地在 10:10、16:10 读取商品常态快照和近 60 天结束的拒退报表。拒退原因按款号和报表起止日匹配，用该周期的「全部原因」行做分母。更早的周期按款和起止日只读查询。BWD 自动出数时点待实测。

每个定时来源读取或校验失败后，保留最近成功结果，隔 5 分钟重试，直到成功后回到原定排程。弹窗「下次执行」在等待重试时显示该次重试时间。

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
