# MusicAlive 产品设计方案与分发化演进路线图

> **文档用途**：作为 [musicalive](file:///c:/Users/tlyer/project/musicalive) 项目的总览与新会话交接文档。包含已完成的产品设计、当前架构与核心能力、近期关于「整合成可分发、跨硬件独立项目」的架构决策，以及下一阶段实施路线图。
>
> **关联设计文档**：
> - 架构总览：[ARCHITECTURE.md](file:///c:/Users/tlyer/project/musicalive/doc/ARCHITECTURE.md)
> - 界面与交互规范：[UI_INTERACTION_SPEC.md](file:///c:/Users/tlyer/project/musicalive/doc/UI_INTERACTION_SPEC.md)
> - 便携设备同步协议：[IPOD_AND_FIIO_SYNC_SPEC.md](file:///c:/Users/tlyer/project/musicalive/doc/IPOD_AND_FIIO_SYNC_SPEC.md)
> - 视觉设计系统：[DESIGN.md](file:///c:/Users/tlyer/project/musicalive/DESIGN.md) / [PRODUCT.md](file:///c:/Users/tlyer/project/musicalive/PRODUCT.md)

---

## 1. 产品定位与愿景

**MusicAlive** 是一套面向 Hi-Fi 与便携播放器爱好者的**一体化无损音乐管理、播放、采集、转码下载与硬件同步工作台**。

- **统一单页体验**：所有能力整合在同一个 Web 工作台内，不跳转到任何第三方后端管理后台。
- **核心闭环**：
  1. **管理与聆听**：高密度无损曲库管理（FLAC / ALAC / WAV / MP3 / M4A）、按歌手 / 专辑 / 风格浏览、浅色 3D Cover Flow、无损在线播放与实时滚动歌词、自建歌单、去重整理与永久删除。
  2. **采集入库**：通过可选采集引擎（默认对接 SqMusic）支持单曲搜索、整张专辑搜索（带封面预览与一键下载）、歌单链接自动清洗解析。
  3. **规范化本地导出**：支持单曲 / 整张专辑 / 多选曲目 / 歌单导出到本地，可选格式（原始母带 / FLAC / ALAC / MP3 320k / AAC 256k），后端自动补齐元数据标签并统一裁切内嵌 **`600×600` RGB JPEG 专辑封面**。
  4. **便携设备原生同步**：通过本机轻量同步桥接程序，自动识别 USB 连接的 **Apple iPod Classic（原厂系统）** 与 **飞傲 X5 III** 等无损播放器，支持自动转码（16-bit/44.1kHz ALAC/AAC）、原生 `iTunesDB`（含 `Hash58` 签名校验）与 `ArtworkDB`/`.ithmb` 封面写入，以及飞傲无损曲库 + `.lrc` + `.m3u8` 增量同步。

---

## 2. 当前已完成状态（v1.0 基线）

当前项目代码已位于 `c:\Users\tlyer\project\musicalive\`，包含三大自研模块：

### 2.1 前端工作台（`web/`，React + TypeScript + Vite）
- **视觉体系**：**Archival Jacket Workspace**（浅色温暖纸感底色 `#F3F2EE` / `#FFFFFF`，钢蓝强调色 `#1F4E79`，Lucide 线性图标，禁止突兀的深色拟物外框）。
- **已实现视图与组件**：
  - [LibraryView.tsx](file:///c:/Users/tlyer/project/musicalive/web/src/components/LibraryView.tsx)：无损曲目列表（无顶部冗余封面条），支持单曲/批量本地导出、单曲/批量永久删除、存为歌单、同步至设备，以及页眉「全部曲目 / 按歌手 / 按专辑 / 按风格 / Cover Flow」快捷切换。
  - [CoverFlowView.tsx](file:///c:/Users/tlyer/project/musicalive/web/src/components/CoverFlowView.tsx)：融入浅色纸感主题的 3D Cover Flow（真 3D 透视切碟、柔和浅色倒影、滚轮/方向键/滑块切换、点击中央封套 **180° 翻转查看专辑曲目并即点即播**）。
  - [AlbumsView.tsx](file:///c:/Users/tlyer/project/musicalive/web/src/components/AlbumsView.tsx) & [CatalogGroupView.tsx](file:///c:/Users/tlyer/project/musicalive/web/src/components/CatalogGroupView.tsx)：按专辑、按歌手、按风格分类浏览与整组打包导出。
  - [ExportModal.tsx](file:///c:/Users/tlyer/project/musicalive/web/src/components/ExportModal.tsx)：本地格式转码导出弹窗（可选 `original` / `flac` / `alac` / `mp3_320` / `aac_256` 及批量 `.lrc` 打包）。
  - [AcquireView.tsx](file:///c:/Users/tlyer/project/musicalive/web/src/components/AcquireView.tsx)：全网搜单曲、**搜专辑（带封面预览 + 一键下载整张专辑）**、QQ/网易云歌单链接清洗解析、下载任务队列管理。
  - [PlaylistsView.tsx](file:///c:/Users/tlyer/project/musicalive/web/src/components/PlaylistsView.tsx)、[DedupView.tsx](file:///c:/Users/tlyer/project/musicalive/web/src/components/DedupView.tsx)、[DevicesView.tsx](file:///c:/Users/tlyer/project/musicalive/web/src/components/DevicesView.tsx)、[ContextDock.tsx](file:///c:/Users/tlyer/project/musicalive/web/src/components/ContextDock.tsx)、[PlayerBar.tsx](file:///c:/Users/tlyer/project/musicalive/web/src/components/PlayerBar.tsx)。

### 2.2 后端网关（`server/`，Python FastAPI + Mutagen + Pillow + FFmpeg）
- [library_scanner.py](file:///c:/Users/tlyer/project/musicalive/server/library_scanner.py)：曲库扫描与索引（含 `genre` 风格提取、歌手/专辑/风格聚合、重复曲目检测、删除曲目并同步清理 `.lrc`/空目录/歌单失效引用）。
- [exporter.py](file:///c:/Users/tlyer/project/musicalive/server/exporter.py)：本地导出引擎（FFmpeg 转码 + Pillow `ImageOps.fit` 统一 `600×600` RGB JPEG 封面 + Mutagen 按容器写回 FLAC/ID3v2.3/MP4 规范标签，多曲自动 `ZIP_STORED` 打包）。
- [sqmusic_client.py](file:///c:/Users/tlyer/project/musicalive/server/sqmusic_client.py)：SqMusic v3.2.2 代理客户端（支持 `searchSong`、`searchAlbum`、`downloadSong`、`downloadAlbum`、歌单解析及 QQ 分享链接 `?ADTAG` 自动清洗、Tomcat 10 `Host: localhost:8099` 兼容）。
- [main.py](file:///c:/Users/tlyer/project/musicalive/server/main.py)：全部 REST API、音频流/封面/歌词服务、外链专辑封面安全代理 `/api/acquire/image-proxy`、SPA 静态资源托管。

### 2.3 本机设备同步插件（`bridge/`，Python FastAPI + WebSocket，端口 `19527`）
- [device_watcher.py](file:///c:/Users/tlyer/project/musicalive/bridge/device_watcher.py)：USB 热插拔监控、iPod Classic `FirewireGuid` 识别、飞傲盘符绑定。
- [transcoder.py](file:///c:/Users/tlyer/project/musicalive/bridge/transcoder.py)：FFmpeg 16-bit/44.1kHz ALAC/AAC 转码（**先转码到本地临时目录再顺序拷贝 + `fsync` 写入 USB 移动盘**，规避 FAT32 写入 `-22`/`WinError 1392`）。
- [ipod_hash58.py](file:///c:/Users/tlyer/project/musicalive/bridge/ipod_hash58.py)：与 Apple 原厂 `libgpod` 比特级一致的 `Hash58` 校验与签名算法（已在真实 iPod Classic 15.7 MB `iTunesDB` 上验证通过）。
- [ipod_itunesdb.py](file:///c:/Users/tlyer/project/musicalive/bridge/ipod_itunesdb.py)：`iTunesDB` 解析、写前自动备份、增量追加曲目与原地修补封面关联（`patch_track_artworks`）。
- [ipod_artwork.py](file:///c:/Users/tlyer/project/musicalive/bridge/ipod_artwork.py)：原生 Classic `ArtworkDB` + RGB565 LE `.ithmb`（格式 `1055`/`1060`/`1061`）写入器；**支持全新出厂 iPod 从零创建 `ArtworkDB`**，并在同步时自动为已存在但缺少封面的曲目补齐封面。
- [fiio_sync.py](file:///c:/Users/tlyer/project/musicalive/bridge/fiio_sync.py)：飞傲 X5 III 无损直传 + `.lrc` + `.m3u8`。

---

## 3. 分发化与跨硬件架构决策（核心讨论结论）

目标是让 MusicAlive 成为一个**可公开发布、可分发给他人、能在任意硬件上一键部署**的完整独立项目。针对各子系统的整合策略达成以下结论：

### 3.1 Navidrome：不再依赖外部容器，改由 MusicAlive 内置 OpenSubsonic API 替代
- **不合并 Navidrome 源码**：Navidrome 为 Go + SQLite 且采用 GPL-3.0 协议，硬合入 Python 项目无意义且引入协议约束。
- **推荐方案**：在 `server/` 中内置轻量 **OpenSubsonic / Subsonic REST API**（约 15 个核心接口：`ping`、`getLicense`、`getAlbumList2`、`getAlbum`、`getArtists`、`getArtist`、`getSong`、`stream`、`getCoverArt`、`search3`、`getPlaylists`、`getPlaylist`、`getGenres`）。
- **收益**：彻底省去 Navidrome 容器（少占内存与磁盘），用户手机端（音流、Symfonium、Amperfy、Substreamer 等）直接连接 MusicAlive 即可听歌。

### 3.2 SqMusic：不硬合源码，作为统一编排中的可选采集子服务（`--profile acquire`）
- **不合并 SqMusic 源码的三大原因**：
  1. **多运行时不兼容**：SqMusic 为 Java 17 (Spring Boot) + MySQL 8 + Node.js（网易云 API），无法单进程合入 Python。
  2. **分发合规与版权安全**：MusicAlive 主体聚焦纯本地无损曲库管理、Cover Flow、格式转换与硬件同步；采集引擎作为独立可选模块（默认关闭或按 profile 开启），避免公开发布带来版权抓取代码风险。
  3. **降低长期维护成本**：第三方音乐平台加密签名与登录接口频繁变动，保持容器化引用可随时 `docker compose pull` 跟进上游更新。
- **用户体验**：通过项目内统一的 `deploy/docker-compose.yml` 一键编排，对外仍只暴露 MusicAlive 单一入口（`:8090`），SqMusic 仅在内网通信；未启用采集 profile 时，前端自动隐藏或柔和提示采集模块未启用。

### 3.3 全硬件 / 多架构支持（脱离 IoTBox 专属绑定）
支持 **群晖 / 飞牛 / 威联通 NAS、x86_64 Linux、树莓派 / 香橙派 / IoTBox ARM64、macOS / Windows Docker Desktop**：
1. **多架构标准镜像（`linux/amd64` + `linux/arm64`）**：
   - `Dockerfile` 使用标准 `python:3.11-slim`（支持 `BASE_IMAGE` / `APT_MIRROR` / `PIP_INDEX_URL` 构建参数，方便国内加速与海外直连）。
   - 配置 GitHub Actions（`docker/build-push-action`）自动发布双架构镜像。
2. **彻底清除硬编码（全量 `.env` 配置驱动）**：
   - 清理代码与前端文案中写死的 `/mnt/ssd/Music`、`192.168.14.120`、`IoTBox`、`1TB 曲库盘`、`Navidrome :4533` 等字样。
   - 统一由 `.env` 控制：`MUSIC_DIR`、`DATA_DIR`、`PORT`、`FFMPEG_THREADS`（ARM 盒子建议 `2`，x86 可设 `4`/`0`）、`ENABLE_ACQUIRE`、`SUBSONIC_USER`、`SUBSONIC_PASSWORD` 等。
3. **统一编排与极简上手**：
   - 核心模式（零外部采集依赖）：`docker compose up -d`
   - 完整模式（含 SqMusic 采集引擎）：`docker compose --profile acquire up -d`

### 3.4 可分发的跨平台设备同步端（`bridge/`）
- **Windows**：封装为带系统托盘图标、状态提示与开机自启开关的单文件/绿色包 `MusicAliveBridge.exe`（PyInstaller 打包，免装 Python 与 FFmpeg），并在网页「便携设备」页提供直接下载入口。
- **macOS / Linux（后续扩展）**：`ipod_hash58.py` / `ipod_itunesdb.py` / `ipod_artwork.py` / `fiio_sync.py` 均为纯 Python 跨平台核心，只需补充 `/Volumes/`（macOS）与 `/media/`（Linux）挂载点扫描与 USB 序列号读取即可实现全平台覆盖。

---

## 4. 目标 Monorepo 目录结构

```text
musicalive/
├── web/                        # 统一前端 (React + TypeScript + Vite)
├── server/                     # 统一后端网关 (FastAPI + 曲库/播放/600×600导出/OpenSubsonic/采集代理)
│   ├── subsonic.py             # 内置 OpenSubsonic v1.16.1 REST API
│   ├── exporter.py             # 本地转码导出 + 600×600 封面 + 标签规范化
│   ├── library_scanner.py      # 曲库扫描、分类聚合、安全删除与同专辑去重
│   ├── sqmusic_client.py       # 可选 SqMusic 采集适配器
│   └── main.py                 # FastAPI 主入口（含可选 API_TOKEN 鉴权）
├── bridge/                     # 桌面设备同步端 (Windows 托盘程序 + macOS/Linux 挂载支持)
│   ├── tray_app.py             # 系统托盘、配对令牌复制与开机自启包装
│   └── build-win-exe.ps1       # PyInstaller 单文件打包脚本
├── deploy/
│   ├── docker-compose.yml      # 统一多架构编排（核心 + --profile acquire）
│   └── .env.example            # 完整环境变量模板
├── tests/
│   └── test_core.py            # 核心安全、OpenSubsonic 与 Hash58 回归测试
├── .github/workflows/ci.yml    # 自动测试、amd64+arm64 Docker 镜像与 Win .exe Release
├── doc/                        # 产品设计、架构与设备同步规范
└── README.md                   # 面向普通用户的快速部署与使用指南
```

---

## 5. 下一阶段实施路线图（供新对话直接执行）

### Phase 1：去硬编码 + 通用多架构分发编排
- [x] 清理前端与后端所有 IoTBox / `/mnt/ssd/Music` / `1TB 曲库盘` / `Navidrome` 硬编码文案与配置；后端 `/api/health` 返回通用存储显示名与已启用的模块状态（例如 `acquire_enabled`、`subsonic_enabled`）。
- [x] 重写根目录或 `server/Dockerfile` 支持多架构与可选国内镜像源构建参数（`ARG BASE_IMAGE=python:3.11-slim`、`ARG APT_MIRROR`、`ARG PIP_INDEX_URL`）。
- [x] 创建 `deploy/docker-compose.yml` 与 `deploy/.env.example`，整合 MusicAlive 核心服务与 `--profile acquire`（SqMusic + MySQL + Netease API），确保 `amd64` / `arm64` 均适用。
- [x] 编写面向普通用户的 `README.md`（含 NAS / Linux / ARM 盒子 3 步部署教程与常见问题）。

### Phase 2：内置 OpenSubsonic API（替代 Navidrome）
- [x] 新增 `server/subsonic.py`，实现 Subsonic v1.16.1 / OpenSubsonic 核心只读与播放接口（支持 `u` + `p` / `t` + `s` 鉴权、JSON 与 XML 双响应格式）。
- [x] 在真实手机端（音流 / Symfonium / Substreamer）或自动化脚本中验证登录、专辑列表、封面、无损流播与搜索。
- [x] 下线或移除单独的 Navidrome 容器依赖，减少部署复杂度与内存占用。

### Phase 3：Windows 同步端打包为托盘 `.exe` + 跨平台扩展
- [x] 为 `bridge/` 增加 `pystray` 系统托盘图标（显示连接状态、打开网页、开机自启勾选、退出）。
- [x] 编写 PyInstaller 打包脚本生成 `MusicAliveBridge.exe`（内置 `imageio-ffmpeg` 或引导检测 FFmpeg），并在 MusicAlive 网页「便携设备」页提供下载与运行引导。
- [x] （可选）在 `bridge/device_watcher.py` 扩展 macOS `/Volumes/` 与 Linux `/media/` 识别。

---

## 6. 已知技术避坑与硬件部署备忘

1. **轻量 ARM 盒子部署注意**（以典型 8GB 系统盘 + 独立数据盘 + 外接曲库盘为例）：
   - 严禁将容器或曲库数据写入小容量系统根目录；将 `DATA_DIR` 与 Docker 数据目录指向大容量数据分区。
   - 每次在低存储设备上重建镜像后执行 `docker image prune -f` 保持空间整洁。
2. **SqMusic Tomcat 10 兼容性**：内网访问 `http://sqmusic:8099`（或 `sqmusic_main:8099`）必须携带 `Host: localhost:8099`；单曲下载 `/api/download/downloadSong` 必须转发完整搜索原始对象（含 `brTypes`），否则报 `bits is null`。
3. **QQ 音乐歌单链接清洗**：`i2.y.qq.com/.../playlist.html?id=xxx&ADTAG=...` 需先清洗为 `https://y.qq.com/n/ryqq_v2/playlist/<id>` 再交给 SqMusic 解析。
4. **iPod Classic 硬件写入（已在真实 160GB iPod Classic 上完成 ALAC 转码、ArtworkDB 创建、`iTunesDB` Hash58 签写与磁盘回读验收）**：
   - FAT32 USB 盘不能直接作为 FFmpeg `-movflags +faststart` 输出目标，必须先转码至本地临时盘再顺序拷贝 + `fsync`。
   - 全新出厂 iPod Classic 没有 `ArtworkDB`，必须自动引导生成 `mhfd` v6 + `mhsd` 1/2/3（含 `1055`/`1060`/`1061` `mhif`）后写入 RGB565 `.ithmb` 并签写 `Hash58`。
   - 写入前自动生成微秒级备份，写后重读磁盘做 `Hash58` 校验后再原子替换；中途失败自动清理孤儿音频文件。
5. **Windows PowerShell 5.1 打包上传**：不要用 `tar -cf - | ssh`（二进制管道会损坏），应先打包 `$env:TEMP\*.tar.gz` 再 `scp` 上传并以 `tar -xzf ... --no-same-permissions` 解压。
