# Product

> **归档提示**：本文档为早期 v1.0 方案记录（原含 Navidrome 与 IoTBox 约定）。当前通用分发架构与最新实现请以 [README.md](README.md) 及 [doc/PRODUCT_DESIGN_AND_ROADMAP.md](doc/PRODUCT_DESIGN_AND_ROADMAP.md) 为准。

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

React + Vite + TypeScript (unified SPA hosted via IoTBox Docker container), paired with a lightweight Python/Node aggregation gateway on IoTBox (`linux/arm64`) that unifies Navidrome (OpenSubsonic API) + SqMusic v3.2.2 REST API, and a lightweight Windows local bridge agent (Python + FastAPI/WebSocket + FFmpeg + Hash58 iTunesDB engine) for USB detection and synchronization of iPod Classic and FiiO X5 III.

## Users

Primary user: a self-hosted music collector and portable Hi-Fi enthusiast running an IoTBOX-3399M (RK3399, 4GB RAM, 16GB eMMC `/data`, 1TB exFAT SSD `/mnt/ssd/Music`) on a home LAN, listening across desktop browsers, mobile Subsonic apps (Stream Music / Amperfy), an Apple iPod Classic (6th/6.5/7th Gen, stock Apple firmware), and a FiiO X5 III lossless DAP.

## Product Purpose

MusicAlive unifies three fragmented workflows—multi-platform lossless music acquisition (SqMusic), personal library curation and high-fidelity playback (Navidrome), and portable hardware synchronization (iPod Classic & FiiO X5 III)—into a single, cohesive, zero-redirect web workspace. Success means searching or pasting a playlist URL, curating tracks, listening with synced lyrics, and syncing lossless music to a plugged-in iPod Classic or FiiO X5 III without ever leaving one browser tab.

## Positioning

Unlike generic NAS music players (which ignore acquisition and legacy Apple hardware) or standalone downloaders (which lack real playback and library management), MusicAlive bridges a home ARM64 server's lossless archive directly to physical portable players (including stock-firmware iPod Classic with real-time FLAC-to-16bit-ALAC transcoding and Hash58 iTunesDB writing) inside one unified operating surface.

## Operating Context

- **Server host**: IoTBOX-3399M (`192.168.14.120`, Debian 11 `aarch64`, Docker CE 29.8, 3.8 GiB usable RAM).
- **Strict 3-tier storage**: `/` (8GB TF card, OS only — zero app data), `/data/apps/<service>` (9.5 GiB eMMC `ext4` — configs, SQLite/MySQL DBs, Docker/containerd), `/mnt/ssd/Music` (954 GiB `exfat` — lossless FLAC archive, removable for Windows).
- **Reusable services on IoTBox**:
  - `sqmusic_main` (v3.2.2, internal port `8099`, web port `8096`) with QQ Music VIP, Netease API (`3001`), Kuwo, Migu, Tidal plugins.
  - `navidrome` (to be deployed at `/data/apps/navidrome`, read-only mount `/mnt/ssd/Music:/music:ro`, OpenSubsonic API for MusicAlive & mobile apps).
- **Client host**: Windows PC running desktop browser + MusicAlive Windows Bridge (`127.0.0.1:19527`) detecting plugged-in iPod Classic (`USB\VID_05AC&PID_1261`, stock firmware) and FiiO X5 III / TF card volumes.

## Capabilities and Constraints

- **All-in-one, zero-redirect workspace**: Search/download (including QQ playlist clean-URL auto-sanitization to work around SqMusic's `?ADTAG` bug), download queue monitoring, library browsing/playlists/deduplication, lossless audio playback with `.lrc` lyrics, and live USB device sync panel must live inside one SPA without opening separate web apps.
- **Hardware constraints**:
  - Stock iPod Classic (`PID_1261`, `REV_1.62`) cannot play FLAC; requires on-the-fly transcoding to 16-bit/44.1kHz ALAC (or optional AAC 256k) and valid `Hash58`-signed `iTunesDB` writing, with automatic `iTunesDB` backup before every write.
  - FiiO X5 III supports native FLAC + `.lrc` + `.m3u8` relative playlists; direct incremental copy to player or TF card.
  - IoTBox containers must be `linux/arm64`, lightweight (`mem_limit` enforced), and keep databases strictly on `/data`.
- **Unresolved hardware state**: The connected iPod Classic (`000A2700210A45CC`) currently reports Windows Code 10 (`CM_PROB_FAILED_START`) and needs driver/USB-2.0 recovery before live write verification.

## Brand Commitments

- **Product name**: `MusicAlive`
- **Project directory**: `c:\Users\tlyer\project\musicalive` (design documents stored in `doc/`).
- **Interaction commitment**: Unified single-page interface with zero external page redirects (`界面要整合，不要跳转`).

## Evidence on Hand

- Live IoTBox server (`192.168.14.120`) with 185 deduplicated lossless tracks (`180` FLAC + `5` MP3, `185` `.lrc`, cover art) in `/mnt/ssd/Music`.
- Live SqMusic v3.2.2 backend and MySQL database (`sqmusicv3`) running at `/data/apps/sqmusic`.
- Physical iPod Classic (`USB\VID_05AC&PID_1261\000A2700210A45CC`) observed on Windows host; `SERVER_CONTEXT.md` at `c:\Users\tlyer\project\Iotbox\SERVER_CONTEXT.md`.

## Product Principles

1. **One continuous listening and operating canvas**: Playback never interrupts when switching between Library, Acquire (Download), Playlists, and Device Sync.
2. **Reuse proven engines, unify the experience**: Delegate acquisition to SqMusic and library/mobile streaming to Navidrome; MusicAlive owns the unified orchestration, UX, and hardware sync bridge.
3. **Zero-trust safety on legacy hardware**: Never mutate an iPod `iTunesDB` without a verified pre-sync backup, Hash58 verification, and clear diff preview of tracks to add/remove.
4. **Honest hardware feedback**: Surface real storage capacities, transcoding progress, format badges (`FLAC 24/96`, `ALAC 16/44`), and live device connection states without fake optimism.
