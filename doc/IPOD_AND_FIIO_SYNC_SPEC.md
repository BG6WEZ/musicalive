# iPod Classic 与飞傲 X5 III 硬件同步技术规范

---

## 1. 实测硬件档案（2026-12-19 实机采集）

### 1.1 Apple iPod Classic
* **USB 硬件标识**：`USB\VID_05AC&PID_1261\000A2700210A45CC`
* **设备判定**：**iPod Classic 第 6 / 6.5 / 7 代**（`PID_1261`，大容量存储固件版本 `REV_1.62`）
* **FirewireGuid**：`000A2700210A45CC`（8 字节硬件序列号，用于 `Hash58` 签名）
* **卷标**：`WZ IPOD`
* **固件类型**：Apple 原厂固件
* **当前观察到的阻塞状态**：Windows 设备管理器报 `CM_PROB_FAILED_START`（代码 10：该设备无法启动），暂未分配盘符。
  * **标准排障步骤**（已内置在 MusicAlive 同步抽屉异常提示中）：
    1. 优先将 30-pin 数据线插入主板原生 **USB 2.0 接口**（部分 Windows 11 USB 3.x xHCI 控制器对老款 iPod Classic 枚举存在电源管理/Code 10 兼容问题）；
    2. 在 iPod 上同时长按 **Menu + 中间选择键** 约 6 秒硬重启，待出现苹果 Logo 后重新插入；
    3. 如仍报 Code 10，可在设备管理器卸载 `Apple iPod` 后扫描硬件改动，或安装 Apple Mobile Device USB 驱动。

### 1.2 飞傲 X5 III（FiiO X5 3rd Gen）
* **音频格式支持**：原生完美支持 **FLAC（含 24-bit/192kHz Hi-Res）、APE、WAV、ALAC、DSD、MP3**。
* **歌词与歌单**：原生识别同目录同名 `.lrc` 歌词与 UTF-8 相对路径 `.m3u8` 歌单。
* **存储接入**：机身存储或双 TF 卡槽（强烈推荐批量同步时通过高速读卡器插入 TF 卡，比 USB 2.0 直连快 5–10 倍；MusicAlive Bridge 同时支持识别 X5 III 卷标和自定义 TF 卡根目录标记 `.musicalive-fiio.json`）。

---

## 2. iPod Classic 原厂系统免 iTunes 安全写入方案

### 2.1 音频转码规范（`ffmpeg`）
原厂 iPod Classic **不支持 FLAC**，且 DAC 硬件/原厂固件仅支持最高 **16-bit / 48kHz**（24-bit Hi-Res ALAC 会卡顿或直接跳过）。因此 Bridge 同步时采用实时转码策略：
* **模式 A（默认，无损 ALAC）**：
  ```bash
  ffmpeg -y -i "<input.flac>" -vn -c:a alac -sample_fmt s16p -ar 44100 -map_metadata 0 "<output.m4a>"
  ```
  *(若源文件本身已是 16-bit / 44.1kHz 或 48kHz 的 ALAC/MP3/AAC，直接原样复制免转码。)*
* **模式 B（省空间，AAC 256kbps）**：
  ```bash
  ffmpeg -y -i "<input.flac>" -vn -c:a aac -b:a 256k -ar 44100 -map_metadata 0 "<output.m4a>"
  ```
* **封面处理**：提取专辑封面缩放为 300×300 JPEG 嵌入 `.m4a`（同时兼容 iPod 封面读取）。

### 2.2 `iTunesDB` 读写与 `Hash58` 硬件校验
iPod Classic 6/6.5/7 代在加载 `iPod_Control/iTunes/iTunesDB` 时，会校验文件头偏移 `0x58` 处的 **20 字节 `Hash58` 签名**（由设备 8 字节 `FirewireGuid` + 固定密钥经 AES-CBC 与 HMAC-SHA1 计算得出；若签名无效，iPod 屏幕上会显示「0 首歌曲」）。

**MusicAlive Bridge 安全写入流程（零损坏保障）**：
1. **自动读取 FirewireGuid**：优先从 `<Drive>:\iPod_Control\Device\SysInfo` / `SysInfoExtended` 提取，并交叉校验 Windows PnP 实例 ID（`000A2700210A45CC`）。
2. **强制同步前备份**：每次写入前，自动将原 `iPod_Control/iTunes/iTunesDB` 复制备份到本地 `%LOCALAPPDATA%\MusicAlive\backups\<guid>_<timestamp>_iTunesDB`（同时保留最近 20 份，可一键回滚恢复）。
3. **增量读取与追加**：完整解析现有 `iTunesDB` 中的所有曲目（`mhit`）与歌单（`mhyp`），保留 iPod 上原有歌曲不丢失，仅将新增曲目分配到 `iPod_Control/Music/F00`～`F49`（4 字符短随机文件名如 `MA01.m4a`，兼容老 iPod 路径长度限制）。
4. **重新计算并写入 `Hash58`**：清零 `db_id` / `unk` / `hash58` 保留字段后计算 20 字节 `Hash58` 写回偏移 `0x58`，原子替换 `iTunesDB`（先写 `.tmp` 再 `os.replace`）。
5. **写入后自检**：立刻重读刚写入的 `iTunesDB` 并重新校验 `Hash58` 签名一致后才标记同步成功。

---

## 3. 飞傲 X5 III 增量同步规范

1. **目录映射**：保持与主曲库一致的 `Music/<歌手>/<专辑>/<歌名> - <歌手>.<ext>` 结构，同时复制同名 `.lrc` 歌词与专辑 `cover.jpg`。
2. **增量对比**：对比相对路径与文件大小（exFAT/FAT32 时间戳精度为 2 秒，以路径+字节数作为幂等判断），已存在文件零重复拷贝。
3. **歌单同步**：将 MusicAlive 中勾选的歌单自动生成标准相对路径 UTF-8 `.m3u8` 文件写入 `<Target>/Playlists/<歌单名>.m3u8`，飞傲音乐 App 扫描即可直接播放。
4. **安全清理（可选）**：支持「仅追加（默认）」与「镜像同步（删除设备中不再勾选的曲目）」两种模式，默认采用**仅追加模式**避免误删播放器上原有的珍藏曲目。
