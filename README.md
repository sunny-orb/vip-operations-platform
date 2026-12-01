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

### 飞书登录与私有配置

已在 `codex/vip-https-preview` 的 `6a5a34d` 新版上接入登录，保留折叠侧栏、数据更新弹窗、数仓来源和定时同步。原本地 `15174` 入口的代码改用已登记飞书回调的 [http://127.0.0.1:5174](http://127.0.0.1:5174)，后端沿用 `18084`，模式为 `business-preview`。

根目录 `.env` 是主要私有配置入口，使用 `.env.example` 查看变量名，不提交凭据。当前工作树的 `.env` 和 `local-data` 复用原项目的同一份私有文件，避免复制凭据和丢失登录会话。`VIP_APP_ID`、`VIP_APP_SECRET` 用于自建应用「唯品会经营工作台」，`VIP_REDIRECT_URI` 本地为 `http://127.0.0.1:5174/api/v1/auth/feishu/callback`，正式为 `https://vip-operations.kktree.cn/api/v1/auth/feishu/callback`。

访问名单由飞书应用可用范围管理，看板不维护本地权限。所有数据接口（含数据更新状态）校验服务端会话。默认登录保持三天（`VIP_SESSION_TTL_SECONDS=259200`），退出立即撤销；可用范围变更在重新登录时校验。飞书请求由后端直连，不读取系统代理，不将飞书 Token 传给前端或保存到数据库。当前使用自建应用的 `client_secret` 授权码流程，`VIP_OAUTH_PKCE_ENABLED=false`；当前租户开启 PKCE 的真实联调返回 `20049`，仅在已验证支持的环境显式启用。

运行这份最新版，在本工作树的两个终端分别执行：

```bash
./scripts/dev-api.sh
```

```bash
npm --prefix apps/web run dev -- --mode business-preview
```

开发端口读取 `.env` 的 `VIP_DEV_WEB_PORT=5174`、`VIP_DEV_API_PORT=18084`，修改配置后重启服务。前端仅从根目录加载开发代理变量，不向浏览器暴露应用密钥。新建环境可先复制 `.env.example` 为 `.env`，凭据文件权限设为 `0600`。

### 登录页设计归档

用户已选定绿色居中卡片布局，品牌、说明和登录操作统一收在卡片内。五个方案及 Playground 保存在本地 `codex/login-playground-20261201` 分支（`476f095`），当前发布分支移除原型和切换入口，仅保留实际飞书登录页。

飞书授权页的应用图标由飞书开放平台单独管理。与登录页绿色 VIP 标识一致的上传文件为 `assets/branding/feishu-app-icon.png`（512 × 512），矢量源文件为同目录 SVG；前端部署不会自动替换飞书后台的图标。

### Docker Compose

在仓库根目录运行，打开 [http://127.0.0.1:8080](http://127.0.0.1:8080)。

```bash
docker compose -f deploy/compose.yaml up --build -d --wait
```

可用 `VIP_WEB_PORT` 更改本地端口。停止服务使用 `docker compose -f deploy/compose.yaml down`。

### 正式域名与发布

正式入口为 [唯品会经营工作台](https://vip-operations.kktree.cn/login)。2026-12-01 发布 `49d2185` 的绿色登录页、飞书授权和三天会话，已通过正式域名的真实登录、刷新保持登录、退出及匿名数据接口 401 验收。[本次 GitHub Actions](https://github.com/sunny-orb/vip-operations-platform/actions/runs/46626875217) 已通过完整 Linux 镜像构建和验收。

当前采用现有的缓存 Python 3.12 运行方式，通过 [Compose](deploy/compose.preview.yaml) 和 [缓存运行配置](deploy/compose.preview.cached.yaml) 接入 Traefik。运行目录为 `/home/songbing/vip-operations-platform/releases/20261201-feishu-login-49d21859`；根目录 `current-release` 记录该路径。发布前核对缓存中 15 个依赖版本与当前锁文件一致，并补齐经过锁文件哈希验证的 `httpx`、`httpcore` 和 `certifi`，在实际 Linux 容器内核验全部 18 个生产依赖及登录接口。

应用凭据保存在服务器根目录 `.env`（0600），Compose 仅传入认证变量。会话持久化到 `/home/songbing/vip-operations-platform/local-data/auth/auth.sqlite3`，目录为 0700、数据库为 0600，由运行用户 UID 1015 写入。当前发布使用 `.preview.env` 的 `VIP_PREVIEW_DEPS_DIR` 和 `VIP_PREVIEW_AUTH_DIR` 指定依赖、会话目录的绝对路径；切换版本时保留该会话目录。

在服务器项目根目录操作当前发布实例：

```bash
cd /home/songbing/vip-operations-platform
vip_release_dir=$(cat current-release)
docker compose -f "$vip_release_dir/compose.preview.yaml" \
  -f "$vip_release_dir/compose.preview.cached.yaml" \
  --env-file .env --env-file "$vip_release_dir/.preview.env" \
  up -d --wait --wait-timeout 90 --no-build --pull never preview
```

发布目录包含文件哈希清单 `release.json`、隔离验收 `candidate-check.json` 和正式验收 `production-check.json`。旧部署目录 `business-preview` 保留，`previous-release.json` 记录旧位置，尚未执行回退测试。线上业务数据源仍待配置，日表与数仓读取继续在本地联调。

完整镜像使用 `deploy/compose.preview.yaml` 的 UID 10001 和 `vip_preview_auth` 命名卷；从当前缓存方式切换前，需迁移会话数据库并匹配写入用户。两种模式在容器内的数据库路径均为 `/var/lib/vip/auth.sqlite3`。

### 本地开发

需要 Node.js 24、Python 3.12 和 `uv`。先在 `apps/web` 执行 `npm ci` 安装前端依赖，再从仓库根目录在两个终端运行 API 和前端，打开 [http://127.0.0.1:5174](http://127.0.0.1:5174)。

```bash
./scripts/dev-api.sh
```

```bash
npm --prefix apps/web run dev -- --mode business-preview
```

使用已登录的 `lark-cli` 在本机联调飞书日表、类目与负责人。在根目录 `.env` 中配置以下变量，再用上面的脚本启动 API。

```bash
VIP_FEISHU_IDENTITY=user
VIP_FEISHU_BASE_TOKEN=你的多维表应用Token
VIP_FEISHU_TABLE_ID=你的经营日表ID
VIP_FEISHU_SYNC_TIME=08:10
VIP_WAREHOUSE_DIMENSIONS=1
VIP_OPERATIONS_SYNC=1
VIP_WPH_RPA_READ=1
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
npm --prefix apps/web run test:auth
npm --prefix apps/web run build
```

| 项目 | 说明 |
| --- | --- |
| 环境配置 | 默认 Compose 用于验证骨架。真数据联调使用上面的本地配置和飞书只读授权。 |
| 部署 | 正式域名已上线飞书登录，运行路径与已验证命令见「正式域名与发布」。业务数据源接入和数据日期另行验收。 |
| 排查 | 请求 `/api/v1/health` 检查 API。Compose 启动时可运行 `docker compose -f deploy/compose.yaml logs api web` 查看日志。 |
