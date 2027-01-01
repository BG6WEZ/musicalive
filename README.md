# MusicAlive

> 面向 Hi-Fi 与便携播放器爱好者的**一体化无损音乐管理、播放、转码导出与硬件同步工作台**。

- **无损曲库与聆听**：支持 FLAC / ALAC / WAV / MP3 / M4A，按歌手 / 专辑 / 风格浏览、浅色 3D Cover Flow（翻转直播）、无损在线播放与 `.lrc` 实时滚动歌词、歌单管理、智能去重与永久删除。
- **局域网无损串流（DLNA / OpenSubsonic / WebDAV）**：内置 **DLNA / UPnP 媒体服务器**（SSDP 自动发现，支持飞傲音乐 / 海贝音乐 / BubbleUPnP / 网播 / 功放免配置无损串流）与 **OpenSubsonic v1.16.1**（音流 / Symfonium / Amperfy 直连），同时支持一键开启 WebDAV 共享文件夹直接拷入拷出音频。
- **规范化本地导出**：支持单曲 / 整张专辑 / 多选曲目 / 歌单导出（原始母带 / FLAC / ALAC / MP3 320k / AAC 256k），FLAC / MP3 / M4A 导出自动补齐元数据并统一裁切内嵌 **`600×600` RGB JPEG 封面**（WAV / APE 原格式保持母带原样）。
- **便携播放器原生同步**：通过本机轻量同步助手（`bridge/`），支持 **Apple iPod Classic 原厂系统**（16-bit/44.1kHz ALAC/AAC 转码、原生 `iTunesDB` + `Hash58` 签名 + `ArtworkDB`/`.ithmb` 封面写入、写前自动备份）与 **飞傲 X5 III** 无损曲库 + 歌词 + 歌单增量同步。
- **跨硬件一键部署**：原生支持 `linux/amd64` 与 `linux/arm64`，适用于群晖 / 飞牛 / 威联通 NAS、x86 Linux、树莓派 / 香橙派 / ARM 开发板及 macOS / Windows Docker Desktop。

---

## 快速部署（3 步上手）

### 第 1 步：准备代码与环境配置

```bash
git clone https://github.com/BG6WEZ/musicalive.git
cd musicalive/deploy
cp .env.example .env
```

编辑 `deploy/.env`，至少修改以下两项为你的实际宿主机路径：

```dotenv
# 你的无损音乐文件夹（例如群晖 /volume1/music、飞牛 /vol1/1000/Music、Linux /mnt/music）
MUSIC_DIR=/path/to/your/music

# MusicAlive 持久化数据目录（存放歌单与缓存）
DATA_DIR=/path/to/musicalive/data

# 访问端口（默认 8090）
PORT=8090
```

> **提示**：
> - ARM 盒子 / 低功耗开发板建议保持 `FFMPEG_THREADS=2`；x86 NAS / PC 可设为 `4` 或 `0`（自动）。
> - 国内网络自行构建镜像时，可在 `.env` 中取消 `APT_MIRROR`、`PIP_INDEX_URL`、`NPM_REGISTRY` 注释以加速。

### 第 2 步：启动服务

#### 方式 A：核心模式（推荐，纯本地曲库，零外部采集依赖）

```bash
docker compose up -d --build
```

#### 方式 B：完整模式（含可选 SqMusic 采集引擎）

如需启用在线搜歌、搜专辑与 QQ/网易云歌单解析，先在 `deploy/.env` 中设置 `ENABLE_ACQUIRE=true`，再执行：

```bash
docker compose --profile acquire up -d --build
```

> 采集子服务（SqMusic / MySQL / 网易云 API）仅运行在 Docker 内网中，对外仍只暴露 MusicAlive 单一入口。

### 第 3 步：打开工作台

浏览器访问：

```text
http://<你的设备IP>:8090
```

---

## 手机端听歌（内置 OpenSubsonic API）

MusicAlive 已内置 **OpenSubsonic / Subsonic v1.16.1** 服务端，无需额外部署 Navidrome 容器。在手机端安装 **音流 / Symfonium / Amperfy / Substreamer** 等任意 Subsonic 客户端，添加服务器即可直接无损串流：

- **服务器地址**：`http://<你的设备IP>:8090`
- **用户名 / 密码**：与 `deploy/.env` 中的 `SUBSONIC_USER` / `SUBSONIC_PASSWORD` 一致（默认 `admin` / `musicalive`，建议部署时修改）
- **支持能力**：`t + s` 令牌认证与密码认证、JSON/XML 双格式、专辑/歌手/风格/歌单浏览、全局搜索、封面缩放、`.lrc` 同步歌词及 HTTP Range 无损流播。

---

## 连接便携设备（iPod Classic / 飞傲 X5 III）

由于浏览器安全沙箱无法直接访问本机 USB 接口，连接便携播放器时需在插有设备的电脑上运行本机同步助手（默认监听 `127.0.0.1:19527`）：

### 方式一：Windows 绿色托盘版 `MusicAliveBridge.exe`（免装 Python 与 FFmpeg）

1. 直接从 [GitHub Releases](https://github.com/BG6WEZ/musicalive/releases/latest) 下载 `MusicAliveBridge.exe`（或在本机 Windows 上自行打包）：
   ```powershell
   powershell -ExecutionPolicy Bypass -File ".\bridge\build-win-exe.ps1"
   ```
   产物位于 `bridge/dist/MusicAliveBridge.exe`（内置 FFmpeg，支持系统托盘状态提示、打开工作台、复制配对令牌、开机自启开关）。
2. 将 `MusicAliveBridge.exe` 复制到服务端 `${DATA_DIR}/musicalive/downloads/`（或在 `.env` 中配置 `BRIDGE_DOWNLOAD_URL` 指向 Release 下载链接），即可在网页「便携设备」页直接一键下载分发。

### 方式二：源码直接运行（Windows / macOS / Linux）

```powershell
# Windows
powershell -ExecutionPolicy Bypass -File ".\bridge\start-bridge.ps1"

# macOS / Linux（支持自动扫描 /Volumes 与 /media 挂载点）
python3 -m bridge.tray_app --headless
```

启动后插入 iPod Classic 或飞傲 X5 III，MusicAlive 网页右上角与右侧同步面板将自动识别设备。

> **首次配对说明（跨机同步：网页在 NAS，同步助手在插 USB 的电脑）**：
> 为防止未授权程序向 USB 播放器写入，首次点击「同步」或「绑定飞傲盘」时会弹出配对令牌输入框。在系统托盘右键点击 **「复制配对令牌」**（或查看 `%LOCALAPPDATA%\MusicAlive\bridge_config.json` / `~/MusicAlive/bridge_config.json` 中的 `pair_token`，也可用环境变量 `BRIDGE_PAIR_TOKEN` 预设）并粘贴即可完成一次性配对。

---

## 目录结构

```text
musicalive/
├── web/              # React + TypeScript + Vite 前端工作台
├── server/           # Python FastAPI 后端网关（曲库 / 流播 / 600×600 导出 / 可选采集代理）
├── bridge/           # 本机 USB 硬件同步助手（iPod Classic / 飞傲 X5 III）
├── deploy/           # 通用多架构 docker-compose.yml 与 .env.example
└── doc/              # 产品设计方案、架构总览与硬件同步协议规范
```

---

## 常见问题（FAQ）

1. **为什么首页没有「在线采集」菜单？**
   - 默认核心模式关闭了采集模块（`ENABLE_ACQUIRE=false`），以保持极低内存占用与纯本地合规运行。如需开启，请在 `deploy/.env` 设置 `ENABLE_ACQUIRE=true` 并以 `docker compose --profile acquire up -d` 启动。
2. **国内环境下 `docker compose build` 慢或超时怎么办？**
   - 在 `deploy/.env` 中取消注释 `APT_MIRROR=mirrors.tuna.tsinghua.edu.cn`、`PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple` 和 `NPM_REGISTRY=https://registry.npmmirror.com`，然后重新构建。
3. **新增或修改音乐文件后如何刷新曲库？**
   - 点击「唱片与曲目」页右上角的「重新扫描」按钮即可全量重新扫描并刷新索引。
4. **ARM 盒子转码导出时 CPU 占用偏高？**
   - 保持 `FFMPEG_THREADS=2`（或设为 `1`）即可平滑控制转码并发负载。
5. **想了解架构与后续路线图？**
   - 请参阅 [doc/PRODUCT_DESIGN_AND_ROADMAP.md](doc/PRODUCT_DESIGN_AND_ROADMAP.md)。
