# Product

<!-- impeccable:product-schema 1 -->

## Platform

web (with optional desktop USB sync tray bridge)

## Stack

React + Vite + TypeScript unified SPA served by a lightweight multi-arch (`linux/amd64` + `linux/arm64`) Python FastAPI server (library scanner, HTTP Range streaming, FFmpeg + Pillow `600×600` cover exporter, built-in OpenSubsonic v1.16.1 API, optional SqMusic acquisition proxy), paired with a cross-platform desktop device bridge (Windows single-file `pystray` `.exe` with bundled FFmpeg, plus macOS/Linux support) for USB detection and synchronization of Apple iPod Classic and FiiO X5 III.

## Users

Self-hosted lossless music collectors and portable Hi-Fi enthusiasts running a NAS (Synology / fnOS / QNAP), Linux server, ARM SBC, or Docker Desktop on a home LAN — listening across desktop browsers, mobile Subsonic apps (Yinliu / Symfonium / Amperfy / Substreamer), stock-firmware Apple iPod Classic (6th/6.5/7th Gen), and FiiO X5 III lossless DAPs.

## Product Purpose

MusicAlive unifies personal lossless library management, high-fidelity playback with synced lyrics, normalized local export (`600×600` album covers), mobile OpenSubsonic streaming, optional music acquisition, and native portable player synchronization (iPod Classic & FiiO X5 III) into a single, cohesive, zero-redirect web workspace.

## Positioning

Unlike generic NAS music players (which ignore normalized export and legacy Apple hardware) or standalone downloaders (which lack playback and library curation), MusicAlive bridges any self-hosted lossless archive directly to desktop browsers, mobile Subsonic clients, and physical portable players (including stock-firmware iPod Classic with on-the-fly 16-bit/44.1kHz ALAC transcoding, `Hash58` `iTunesDB` signing, and `ArtworkDB` generation) inside one unified operating surface.

## Operating Context

- **Server host**: Any Docker-capable `linux/amd64` or `linux/arm64` machine via `deploy/docker-compose.yml` and `.env` (`MUSIC_DIR`, `DATA_DIR`, `PORT`, `FFMPEG_THREADS`, `API_TOKEN`, `ENABLE_SUBSONIC`, `ENABLE_ACQUIRE`).
- **Core mode**: Single container (`~60–120 MiB` RAM) with zero external database or acquisition dependencies; built-in OpenSubsonic replaces external Navidrome containers.
- **Optional acquisition profile**: `--profile acquire` adds internal-only SqMusic + MySQL + Netease API behind the single MusicAlive gateway.
- **Desktop client**: Browser + `MusicAliveBridge` (`127.0.0.1:19527`, protected by LAN Origin + `X-Bridge-Token` pairing) for USB player discovery and syncing.

## Capabilities and Constraints

- **All-in-one, zero-redirect workspace**: Library browsing (Tracks / Cover Flow / Artists / Albums / Genres), playlists, same-album deduplication, lossless playback with `.lrc` lyrics, normalized export, optional acquisition, and live USB device sync panel live inside one SPA.
- **Hardware constraints**:
  - Stock iPod Classic (`PID_1261`) cannot play FLAC; requires on-the-fly transcoding to 16-bit/44.1kHz ALAC (or optional AAC 256k), `Hash58`-signed `iTunesDB` writing with `fsync` + disk read-back verification, microsecond pre-write backups, and RGB565 `ArtworkDB`/`.ithmb` rendering.
  - FiiO X5 III supports native FLAC + `.lrc` + `.m3u8` relative playlists via incremental copy.

## Product Principles

1. **One continuous listening and operating canvas**: Playback never interrupts when switching between Library, Cover Flow, Playlists, Acquire, and Device Sync.
2. **Self-contained core, modular extensions**: Core local management, export, and OpenSubsonic work out of the box in one container; acquisition is strictly opt-in.
3. **Zero-trust safety on legacy hardware and user files**: Never delete non-audio user files during track deletion; never mutate an iPod `iTunesDB` without a pre-sync backup, `fsync` + read-back `Hash58` verification, and orphan cleanup on error.
4. **Honest hardware feedback**: Surface real storage capacities, transcoding progress, format badges (`FLAC 24/96`, `ALAC 16/44`), and live device connection states without fake optimism.
