# MusicAlive 系统架构设计文档（v1.2.1）

> **项目定位**：面向无损音乐收藏者与便携 Hi-Fi 播放器用户的**跨硬件一体化音乐工作台**，把「本地无损曲库管理与播放」「600×600 规范化转码导出」「内置 OpenSubsonic 移动端流媒体」「可选在线采集」以及「iPod Classic / 飞傲 X5 III 原生 USB 同步」整合到**单个零跳转 Web 页面**中。

---

## 1. 设计目标与架构原则

1. **零跳转统一工作台**：用户在 `http://<你的设备IP>:8090` 一个网页内完成曲库浏览、3D Cover Flow、无损播放与 `.lrc` 实时歌词、歌单编排、去重清理、本地转码下载、可选在线采集以及 USB 播放器一键同步，播放条常驻底部永不中断。
2. **开箱即用，硬件无关（`linux/amd64` + `linux/arm64`）**：
   - 全量通过 `deploy/.env` 配置驱动（`MUSIC_DIR`、`DATA_DIR`、`PORT`、`FFMPEG_THREADS`、`API_TOKEN`、`SUBSONIC_USER/PASSWORD`、`ENABLE_ACQUIRE`），无缝适配群晖 / 飞牛 / 威联通 NAS、x86 Linux、树莓派 / 香橙派等 ARM 开发板以及 macOS / Windows Docker Desktop。
   - **内置 OpenSubsonic v1.16.1 服务端**：无需额外运行 Navidrome 容器，手机端（音流 / Symfonium / Amperfy / Substreamer）直接连接 `:8090` 即可无损串流。
   - **可选采集引擎（`--profile acquire`）**：默认核心模式纯本地零外部依赖；按需启用采集 profile 时，SqMusic + MySQL + Netease API 仅运行在 Docker 内部桥接网络中，对外仍只暴露 MusicAlive 单一入口。
3. **跨平台本机硬件同步桥接（`127.0.0.1:19527`）**：
   - 浏览器出于安全沙箱无法直连 USB 设备；在插有播放器的桌面端运行极轻量 `MusicAliveBridge`（Windows 单文件托盘 `.exe` 内置 FFmpeg，或 macOS / Linux 源码运行）。
   - 采用 **LAN 来源限制 + 24 位随机配对令牌（`X-Bridge-Token`）** 双重保护写操作，所有 iPod `iTunesDB` 写入均执行「微秒级自动备份 → `fsync` 落盘 → 写后磁盘回读 `Hash58` 校验 → 原子替换」。

---

## 2. 总体拓扑架构

```text
┌────────────────────────────────────────────────────────────────────────────┐
│                     用户桌面端（Windows / macOS / Linux）                   │
│                                                                            │
│  ┌───────────────────────────────────────┐   WS / HTTP (127.0.0.1:19527)  │
│  │  浏览器：MusicAlive 统一 SPA 工作台    │ ◄────────────────────────────► │
│  │  (http://<server-ip>:8090)            │   ┌──────────────────────────┐ │
│  │  · 唱片曲目 / Cover Flow / 分类浏览   │   │ MusicAlive Device Bridge │ │
│  │  · 歌单编排 / 同专辑去重 / 安全删除   │   │ (Tray .exe / Python WS)  │ │
│  │  · 600×600 规范化转码导出             │   │ · USB / 挂载点实时监听   │ │
│  │  · 无损播放 + .lrc 实时滚动歌词       │   │ · X-Bridge-Token 配对鉴权│ │
│  │  · 便携播放器实时同步抽屉             │   │ · FFmpeg 16-bit ALAC/AAC │ │
│  └──────────────────┬────────────────────┘   │ · Hash58 + ArtworkDB 写入│ │
│                     │                        │ · FiiO FLAC+.lrc+.m3u8   │ │
│                     │ LAN HTTP / Range       └─────┬──────────────┬─────┘ │
└─────────────────────┼──────────────────────────────┼──────────────┼───────┘
                      │                              │ USB          │ USB/TF
                      ▼                              ▼              ▼
┌─────────────────────────────────────────────┐  ┌──────────┐  ┌──────────┐
│    任意宿主机（NAS / Linux / ARM / Docker）  │  │  iPod    │  │  飞傲    │
│    linux/amd64 或 linux/arm64               │  │ Classic  │  │  X5 III  │
│                                             │  │ (6/7G)   │  │ (FLAC)   │
│  ┌───────────────────────────────────────┐  │  └──────────┘  └──────────┘
│  │ musicalive (:8090)                    │  │
│  │ · 托管 React+Vite+TS 统一前端静态包    │  │   ┌──────────────────────┐
│  │ · FastAPI 聚合网关                    │  │   │ 手机端 Subsonic App  │
│  │   ├─ /api/library/* 曲库扫描与分类    │◄─┼───┤ 音流 / Symfonium /   │
│  │   ├─ /api/stream/*  HTTP Range 流播   │  │   │ Amperfy / Substreamer│
│  │   ├─ /api/export/*  600×600 转码导出  │  │   └──────────────────────┘
│  │   ├─ /rest/*        内置 OpenSubsonic │  │
│  │   ├─ /api/bridge/*  同步助手下载引导  │  │
│  │   └─ /api/acquire/* 可选采集代理      │  │
│  └──────────┬──────────────────┬─────────┘  │
│             │ :rw              │ 内网通信（可选 --profile acquire）
│             ▼                  ▼            │
│    ${MUSIC_DIR}:/music   ┌───────────────┐  │
│    ${DATA_DIR}:/app/data │ SqMusic + DB  │  │
│                          │ + Netease API │  │
│                          └───────────────┘  │
└─────────────────────────────────────────────┘
```

---

## 3. 代码仓库目录结构

```text
musicalive/
├── README.md                      # 面向普通用户的快速部署、手机端连接与 FAQ
├── DESIGN.md                      # 视觉设计系统（Archival Jacket Workspace）
├── PRODUCT.md                     # 产品定位与核心原则
├── doc/
│   ├── ARCHITECTURE.md            # 本文档：通用系统架构与接口契约
│   ├── PRODUCT_DESIGN_AND_ROADMAP.md # 产品方案与演进路线图
│   ├── UI_INTERACTION_SPEC.md     # 统一界面与交互规范
│   └── IPOD_AND_FIIO_SYNC_SPEC.md # iPod Classic Hash58/ArtworkDB 与飞傲同步规范
├── server/                        # 跨架构统一后端（FastAPI, Python 3.11）
│   ├── main.py                    # 入口：SPA 静态托管、REST API 与可选 API_TOKEN 鉴权
│   ├── library_scanner.py         # 曲库扫描、分类聚合、同专辑去重、安全删除与原子歌单存储
│   ├── exporter.py                # FFmpeg 转码 + Pillow 600×600 封面 + Mutagen 标签写回
│   ├── subsonic.py                # 内置 OpenSubsonic / Subsonic v1.16.1 REST API
│   ├── sqmusic_client.py          # 可选 SqMusic 采集代理与 QQ 分享链接清洗
│   ├── Dockerfile                 # 多阶段、多架构（amd64 + arm64）容器构建
│   └── requirements.txt
├── web/                           # React + Vite + TypeScript 统一前端工作台
│   ├── index.html
│   ├── package.json
│   └── src/
│       ├── main.tsx
│       ├── App.tsx                # 零跳转主工作台与全局音频引擎
│       ├── styles/tokens.css      # 浅色纸感 + 钢蓝强调设计 Token
│       ├── api/client.ts          # Server API + Bridge API 双端 SDK（含令牌自动引导）
│       └── components/            # LibraryView, CoverFlowView, AlbumsView, CatalogGroupView,
│                                  # PlaylistsView, DedupView, AcquireView, DevicesView,
│                                  # ContextDock, ExportModal, PlayerBar
├── bridge/                        # 桌面便携设备同步助手（常驻 127.0.0.1:19527）
│   ├── main.py                    # FastAPI + WebSocket（LAN Origin + X-Bridge-Token 鉴权）
│   ├── tray_app.py                # pystray 系统托盘、配对令牌复制与 Windows 开机自启
│   ├── device_watcher.py          # Windows WMI/PnP + macOS /Volumes + Linux /media 探测
│   ├── ipod_hash58.py             # iPod Classic 6/7G Hash58 签名与校验（纯 Python）
│   ├── ipod_itunesdb.py           # iTunesDB 解析、微秒备份、fsync + 回读校验写入
│   ├── ipod_artwork.py            # 原生 ArtworkDB + RGB565 .ithmb（1055/1060/1061）写入
│   ├── transcoder.py              # FFmpeg 本地临时转码 + 顺序拷贝 fsync 写入 USB
│   ├── fiio_sync.py               # 飞傲 X5 III / TF 卡 FLAC + .lrc + .m3u8 增量同步
│   ├── build-win-exe.ps1          # PyInstaller 单文件打包脚本（内嵌 FFmpeg）
│   ├── start-bridge.ps1           # Windows 源码启动脚本
│   └── requirements.txt
├── deploy/
│   ├── docker-compose.yml         # 统一多架构编排（核心模式 + --profile acquire）
│   └── .env.example               # 完整环境变量模板
├── tests/
│   └── test_core.py               # 安全删除、去重、流播、OpenSubsonic、Hash58 与 Bridge 鉴权测试
└── .github/workflows/ci.yml       # 自动单测、双架构 Docker 镜像与 Windows .exe Release
```

---

## 4. 核心 API 契约

### 4.1 服务端聚合网关（`http://<server-ip>:8090`）

| 模块 | 接口 | 说明 |
| :--- | :--- | :--- |
| **系统概览** | `GET /api/health` | 返回版本、曲库统计、存储容量、`auth_required` 与各模块启用状态 |
| **曲库浏览** | `GET /api/library/tracks`<br>`GET /api/library/albums`<br>`GET /api/library/artists`<br>`GET /api/library/genres` | 支持关键词/歌手/专辑/风格/格式筛选，返回采样率、位深、封面与 `.lrc` 标记 |
| **曲库维护** | `POST /api/library/rescan`<br>`POST /api/library/tracks/delete` | 全量重扫索引；安全删歌（仅删音频与同名 `.lrc`，绝不误删同目录用户文件） |
| **歌单管理** | `GET/POST/PUT/DELETE /api/playlists` | 原子持久化于 `${DATA_DIR}/playlists.json`，支持新建、重命名、增删曲目 |
| **流媒体与歌词** | `GET /api/stream/{track_id}`<br>`GET /api/cover/{track_id}`<br>`GET /api/lyrics/{track_id}` | 支持 HTTP Range 内联无损流播、目录/内嵌封面提取与 `.lrc` 时间轴解析 |
| **规范化导出** | `GET /api/export/formats`<br>`POST /api/export/download` | 单曲直出或批量 `ZIP_STORED` 打包，FLAC/MP3/M4A 自动写标签并内嵌 `600×600` JPEG 封面 |
| **内置 OpenSubsonic** | `GET/POST /rest/{method}[.view]` | Subsonic v1.16.1 / OpenSubsonic 协议（`t+s` / `p` 鉴权，JSON/XML 双格式，支持 `stream`、`getCoverArt`、`getLyricsBySongId` 等） |
| **可选采集代理** | `/api/acquire/*` | 仅在 `ENABLE_ACQUIRE=true` 时启用，代理 SqMusic 搜索/专辑下载/歌单清洗解析/队列管理 |
| **同步端分发** | `GET /api/bridge/info`<br>`GET /api/bridge/download` | 返回 `MusicAliveBridge.exe` 本地下载或外部 Release 下载地址 |

> 当 `.env` 配置了 `API_TOKEN` 时，所有写操作接口自动要求 `X-API-Token` 或 `Authorization: Bearer <token>`。

### 4.2 本机设备同步助手（`http://127.0.0.1:19527`）

| 接口 | 鉴权 | 说明 |
| :--- | :--- | :--- |
| `GET /health` | 无需 | 返回版本、`pair_required`、FFmpeg 路径与设备数量 |
| `GET /devices` & `WS /ws/events` | LAN CORS | 实时广播已挂载的 iPod Classic（型号、FirewireGuid、盘符、曲目数、备份）与飞傲 X5 III |
| `POST /devices/bind-fiio` | LAN Origin + `X-Bridge-Token` | 绑定或解除指定盘符/挂载点为飞傲同步盘 |
| `POST /sync/preview` | LAN CORS | 对比目标曲目与设备已有曲库，计算新增/跳过/需转码数与容量校验 |
| `POST /sync/start` | LAN Origin + `X-Bridge-Token` | 校验局域网 `server_url` 与剩余空间后启动后台同步，通过 WebSocket 实时推送进度 |

---

## 5. 资源占用参考

| 模式 | 常驻内存参考 | 说明 |
| :--- | :--- | :--- |
| **核心模式**（`docker compose up -d`） | `~60 – 120 MiB` | 单容器运行（Web 工作台 + 曲库 + 导出 + 内置 OpenSubsonic），轻松跑在 1GB+ RAM 轻量设备 |
| **完整模式**（`--profile acquire`） | `~550 – 800 MiB` | 额外启动内网 SqMusic + MySQL 8 + Netease API，建议宿主机至少 2GB 可用内存 |
