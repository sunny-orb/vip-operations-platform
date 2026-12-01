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

### 登录页设计预览

本地开发服务启动后，打开 [登录页 Playground](http://127.0.0.1:5174/login?playground=1&variant=A)。提供 A 简约留白、B 森林双栏、C 品牌洋红、D 夜航工作台、E 暖纸编辑五个方案，可切换桌面／手机尺寸、全屏查看、用左右方向键切换、标记候选和复制方案链接。候选只在当前页面保留。A 版按用户反馈恢复绿色，将品牌、说明和操作统一收在居中卡片内，与实际登录页共用布局；其余方案保留用于对比。预览里的登录按钮只演示反馈，不发起授权。原型组件只在开发模式加载，生产构建不包含预览界面。

### Docker Compose

在仓库根目录运行，打开 [http://127.0.0.1:8080](http://127.0.0.1:8080)。

```bash
docker compose -f deploy/compose.yaml up --build -d --wait
```

可用 `VIP_WEB_PORT` 更改本地端口。停止服务使用 `docker compose -f deploy/compose.yaml down`。

### 业务预览

入口为 [唯品会业务预览](https://vip-operations.kktree.cn/cockpit)，发布目录为服务器上的 `/home/songbing/vip-operations-platform`。GitHub Actions 构建并核验 `linux/amd64` 镜像。服务器加载已核验的镜像，使用 [预览 Compose](deploy/compose.preview.yaml) 加入现有 Traefik 网络并注册唯品独立 HTTPS 路由。预览提供五个页面，数据接口返回接入状态。

`VIP_PREVIEW_IMAGE` 填本次构建提交对应的镜像标签。发布时用 `docker compose -f compose.preview.yaml --env-file ../.env --env-file .preview.env up -d --wait --no-build --pull never preview` 启动唯品服务。根目录 `.env` 提供应用凭证，`.preview.env` 选择镜像；Compose 只向预览容器传入认证所需变量，不传数仓或定时取数配置。验收可信 HTTPS、登录、退出、五个页面及 `/api/v1/health`，匿名业务请求应为 401。需要撤回时，使用同一 Compose 和环境文件停止 `preview` 服务。

当前服务器运行目录为 `/home/songbing/vip-operations-platform/business-preview`。本次 GitHub Actions 未能启动，发布使用 [缓存镜像配置](deploy/compose.preview.cached.yaml)，只读挂载先前安装的锁定依赖和本次预览包。操作这一发布实例时，在上述目录执行 Compose，并依次传入 `-f compose.preview.yaml -f compose.preview.cached.yaml --env-file .preview.env`。

接入登录后，缓存发布还需增加 `--env-file ../.env`（放在 `.preview.env` 之前）。完整镜像使用已初始化为 UID 10001 的 `vip_preview_auth` 会话卷；缓存模式改为 `../local-data/auth` 的可写独立绑定目录，发布前需由运行用户 UID 1015 创建并设为 0700。两种模式的数据库都位于 `/var/lib/vip/auth.sqlite3`，保留三天会话并支持重启。旧版缓存 `deps` 的生产依赖可能不含 `httpx`，不能直接沿用：需按当前 `apps/api/uv.lock` 在相同 Linux/Python 环境重建依赖，并在实际缓存镜像中验收 `import httpx` 后再发布。此轮未操作线上发布。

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
| 部署 | 驾驶舱通过验收后先发布测试环境，核对服务健康、登录权限和页面数据日期。生产地址、发布及回退命令在部署验证后补录。 |
| 排查 | 请求 `/api/v1/health` 检查 API。Compose 启动时可运行 `docker compose -f deploy/compose.yaml logs api web` 查看日志。 |
