# MusicAlive 系统架构设计文档

> **归档提示**：本文档记录了早期 v1.0（含 Navidrome 与 IoTBox 部署）架构；当前已演进为内置 OpenSubsonic API + 跨硬件多架构通用编排，最新架构请以 [README.md](../README.md) 与 [PRODUCT_DESIGN_AND_ROADMAP.md](PRODUCT_DESIGN_AND_ROADMAP.md) 为准。

> **项目定位**：面向私人无损曲库与便携 Hi-Fi 播放器用户的**一体化音乐工作台**，把「多平台无损采集下载」「私人曲库管理与无损播放」「Windows 端 iPod Classic / 飞傲 X5 III 自动识别与同步」整合到**单个零跳转 Web 页面**中。

---

## 1. 设计目标与复用原则

1. **零跳转统一界面**：用户在 `http://192.168.14.120:8090` 一个网页内完成搜歌、解析歌单下载、浏览专辑/曲目、无损播放+同步歌词、查看并一键同步 USB 播放器，播放条常驻底部永不中断。
2. **最大化复用成熟引擎**：
   * **采集引擎复用**：直接复用已在 IoTBox 运行的 `SqMusic v3.2.2`（`sqmusic_main:8099`，支持 QQ 音乐 VIP、网易云 API、酷我、咪咕、Tidal），并在 MusicAlive 网关层内置 **QQ 音乐歌单分享链接清洗器**（自动剥离 `?ADTAG=...` 等后缀，彻底绕开 SqMusic 原生解析 Bug）。
   * **曲库与移动端流媒体复用**：在 IoTBox 加装极轻量的 **`Navidrome`**（OpenSubsonic 标准协议，仅占 ~40MB 内存），既供手机端 App（音流 / Amperfy / Symfonium）随时听歌，也为 MusicAlive 提供封面、标签、歌单与流媒体直出能力。
   * **本地转码与硬件同步**：在 Windows 宿主机运行极轻量 `MusicAlive Windows Bridge`（Python + FastAPI + WebSocket + `ffmpeg` + `Hash58` iTunesDB 引擎），无感检测 USB 插拔并实时推送到网页端。
3. **严格遵守 IoTBOX-3399M 三层存储红线**：
   * **第 1 层 `/`（8GB TF 卡）**：零业务文件写入。
   * **第 2 层 `/data`（16GB 板载 eMMC，`ext4`）**：存放 `Navidrome` SQLite 索引库（`/data/apps/navidrome/`）、`MusicAlive` Compose 与服务配置（`/data/apps/musicalive/`）、iPod 数据库安全备份（`/data/apps/musicalive/backups/`）。
   * **第 3 层 `/mnt/ssd/Music`（1TB 外接固态，`exfat`）**：唯一无损主曲库目录，`Navidrome` 以只读（`:ro`）挂载，`MusicAlive Gateway` 提供元数据扫描、去重与音频/歌词直读。

---

## 2. 总体拓扑架构

```text
┌────────────────────────────────────────────────────────────────────────────┐
│                     Windows 宿主机（用户桌面端）                            │
│                                                                            │
│  ┌───────────────────────────────────────┐   WS / HTTP (127.0.0.1:19527)  │
│  │  浏览器：MusicAlive 统一 SPA 工作台    │ ◄────────────────────────────► │
│  │  (http://192.168.14.120:8090)         │   ┌──────────────────────────┐ │
│  │  · 唱片与曲目 / 歌单 / 去重            │   │ MusicAlive Windows Bridge│ │
│  │  · SqMusic 采集与下载队列              │   │ (Python FastAPI + WS)    │ │
│  │  · 无损播放 + .lrc 实时滚动歌词        │   │ · USB 插拔实时监听       │ │
│  │  · 实时 USB 播放器同步抽屉             │   │ · FFmpeg (FLAC→16b ALAC) │ │
│  └──────────────────┬────────────────────┘   │ · Hash58 iTunesDB 读写   │ │
│                     │                        │ · FiiO FLAC+.lrc+.m3u8   │ │
│                     │ LAN HTTP / Stream      └─────┬──────────────┬─────┘ │
└─────────────────────┼──────────────────────────────┼──────────────┼───────┘
                      │                              │ USB          │ USB/TF
                      ▼                              ▼              ▼
┌─────────────────────────────────────────────┐  ┌──────────┐  ┌──────────┐
│        IoTBOX-3399M (192.168.14.120)        │  │  iPod    │  │  飞傲    │
│        Debian 11 aarch64 · Docker CE        │  │ Classic  │  │  X5 III  │
│                                             │  │ (6/7G)   │  │ (FLAC)   │
│  ┌───────────────────────────────────────┐  │  └──────────┘  └──────────┘
│  │ musicalive_app (:8090, mem: 384m)     │  │
│  │ · 托管 React+Vite+TS 统一前端静态包    │  │
│  │ · FastAPI 聚合网关 (/api/*)            │  │
│  │   ├─ /api/library/*  直读 + Navidrome  │  │
│  │   ├─ /api/stream/*   FLAC 直出 + .lrc  │  │
│  │   ├─ /api/acquire/*  代理 SqMusic API  │  │
│  │   └─ /api/dedup/*    硬盘与记录去重    │  │
│  └──────────┬──────────────────┬─────────┘  │
│             │ sq-app-network   │            │
│  ┌──────────▼──────┐  ┌────────▼─────────┐  │
│  │ navidrome :4533 │  │ sqmusic_main     │  │
│  │ (mem: 256m)     │  │ :8099 + mysql    │  │
│  │ /data/apps/navi │  │ + netease_api    │  │
│  └──────────┬──────┘  └────────┬─────────┘  │
│             │ :ro              │ :rw        │
│             ▼                  ▼            │
│       /mnt/ssd/Music (1TB exFAT 主曲库)      │
└─────────────────────────────────────────────┘
```

---

## 3. 代码仓库目录结构（`c:\Users\tlyer\project\musicalive`）

```text
musicalive/
├── PRODUCT.md                     # Impeccable 产品定义真源
├── DESIGN.md                      # Impeccable 视觉设计系统文档（验收后自动生成）
├── doc/
│   ├── ARCHITECTURE.md            # 本文档：系统架构与接口设计
│   ├── UI_INTERACTION_SPEC.md     # 统一界面与交互规范
│   └── IPOD_AND_FIIO_SYNC_SPEC.md # iPod Classic Hash58 与飞傲 X5 III 同步规范
├── server/                        # IoTBox 聚合后端（FastAPI, Python 3.11+）
│   ├── main.py                    # 入口：静态前端托管 + 全部聚合 API
│   ├── sqmusic_client.py          # SqMusic 自动鉴权 + QQ URL 自动清洗代理
│   ├── library_scanner.py         # /mnt/ssd/Music 高速索引、封面/歌词读取、去重
│   ├── navidrome_client.py        # Navidrome OpenSubsonic 歌单与星标桥接
│   ├── Dockerfile                 # 多阶段构建（Node 构建前端 + Python 轻量运行）
│   └── requirements.txt
├── web/                           # React + Vite + TypeScript 统一前端
│   ├── index.html
│   ├── package.json
│   └── src/
│       ├── main.tsx
│       ├── App.tsx                # 零跳转主工作台壳层
│       ├── styles/tokens.css      # Archival Jacket Workspace 设计 Token
│       ├── api/                   # IoTBox Gateway + Windows Bridge 双端 SDK
│       ├── store/                 # 全局播放状态（跨视图永不中断）与设备状态
│       └── components/            # TopBar, NavRail, LibraryView, AcquireView,
│                                  # DeviceSyncDock, LyricsPanel, PlayerBar
├── bridge/                        # Windows 本地设备同步助手（常驻 127.0.0.1:19527）
│   ├── main.py                    # FastAPI + WebSocket（CORS 放行局域网网页）
│   ├── device_watcher.py          # WMI/PnP 实时检测 iPod Classic 与飞傲 X5 III
│   ├── ipod_hash58.py             # iPod Classic 6/7G Hash58 签名算法（纯 Python）
│   ├── ipod_itunesdb.py           # iTunesDB 增量解析、安全备份与写入引擎
│   ├── transcoder.py              # FFmpeg FLAC → 16-bit/44.1kHz ALAC / AAC 转码
│   ├── fiio_sync.py               # 飞傲 X5 III / TF 卡 FLAC + .lrc + .m3u8 增量同步
│   ├── start-bridge.ps1           # Windows 一键启动脚本（可加开机自启）
│   └── requirements.txt
└── deploy/
    ├── navidrome-compose.yml      # IoTBox /data/apps/navidrome/docker-compose.yml
    └── musicalive-compose.yml     # IoTBox /data/apps/musicalive/docker-compose.yml
```

---

## 4. 核心 API 契约

### 4.1 IoTBox 聚合网关（`http://192.168.14.120:8090/api`）

| 模块 | 接口 | 说明 |
| :--- | :--- | :--- |
| **系统概览** | `GET /api/health` | 返回曲库统计、`/mnt/ssd` 剩余空间、SqMusic 与 Navidrome 连通状态 |
| **曲库浏览** | `GET /api/library/tracks` | 支持按关键词/歌手/专辑/格式筛选，返回完整元数据（采样率、位深、封面、是否有 `.lrc`） |
| **专辑列表** | `GET /api/library/albums` | 按专辑聚合曲目、封面路径与总时长 |
| **歌单管理** | `GET/POST/PUT/DELETE /api/playlists` | 持久化于 `/data/apps/musicalive/playlists.json`（同时导出 `.m3u8` 供 Navidrome 与飞傲使用） |
| **流媒体与歌词** | `GET /api/stream/{track_id}`<br>`GET /api/cover/{track_id}`<br>`GET /api/lyrics/{track_id}` | 支持 HTTP Range 拖动播放无损 FLAC；自动提取同目录 `.jpg` 或音频内嵌封面；解析 `.lrc` 时间轴 |
| **采集下载（复用 SqMusic）** | `GET /api/acquire/search`<br>`POST /api/acquire/download`<br>`POST /api/acquire/parse-url`<br>`GET /api/acquire/tasks` | 服务端自动维护 SqMusic JWT，并自动把 `i2.y.qq.com/...playlist.html?id=xxx` 或带 `?ADTAG` 的链接清洗为纯净 `https://y.qq.com/n/ryqq_v2/playlist/{id}` |
| **曲库去重** | `GET /api/dedup/scan`<br>`POST /api/dedup/clean` | 扫描同名不同专辑 / MD5 重复曲目，支持一键安全清理并自动联动重扫索引 |

### 4.2 Windows 本地设备桥接助手（`http://127.0.0.1:19527`）

| 接口 | 说明 |
| :--- | :--- |
| `GET /health` | 返回桥接器版本、`ffmpeg` 可用性、本机状态 |
| `GET /devices` & `WS /ws/events` | 实时广播已连接的 USB 设备：iPod Classic（含型号、FirewireGuid、盘符、是否 Code 10 异常及修复指引、已有曲目数）、飞傲 X5 III / TF 卡 |
| `POST /sync/preview` | 对比所选歌单/曲目与目标设备现状，返回精确差异（新增/跳过/需转码数量、预估体积、空间校验） |
| `POST /sync/start` | 启动后台增量同步任务，通过 WebSocket 实时推送逐首下载/转码/写入/Hash58 签名进度 |
| `POST /devices/{id}/eject` | 刷新缓存后安全弹出 USB 卷 |

---

## 5. 资源预算（IoTBOX-3399M 4GB RAM 校验）

| 服务 | 内存上限 | 预计常驻 | 落盘位置 |
| :--- | :--- | :--- | :--- |
| 已有 SqMusic 全家桶（4 容器） | `1.9 GiB` | `~500 MiB` | `/data/apps/sqmusic` |
| 新增 `navidrome` | `256 MiB` | `~45 MiB` | `/data/apps/navidrome` |
| 新增 `musicalive_app` | `384 MiB` | `~65 MiB` | `/data/apps/musicalive` |
| **整机合计** | **`~2.54 GiB`** | **`~610 MiB`** | 完全处于 `3.8 GiB` 可用内存安全区内 |
