export interface Track {
  id: string;
  title: string;
  artist: string;
  album: string;
  genre: string;
  duration: number;
  format: string;
  sample_rate: number;
  bits_per_sample: number;
  bitrate: number;
  spec_label: string;
  is_lossless: boolean;
  needs_ipod_transcode: boolean;
  size_bytes: number;
  mtime: number;
  rel_path: string;
  has_lrc: boolean;
  has_cover: boolean;
}

export interface AlbumSummary {
  id: string;
  album: string;
  artist: string;
  track_count: number;
  total_duration: number;
  total_size_bytes: number;
  cover_track_id: string;
  has_cover: boolean;
  spec_label: string;
  latest_mtime: number;
  track_ids: string[];
}

export interface ArtistSummary {
  id: string;
  name: string;
  track_count: number;
  album_count: number;
  total_size_bytes: number;
  cover_track_id: string;
  has_cover: boolean;
  latest_mtime: number;
  track_ids: string[];
}

export interface GenreSummary {
  id: string;
  name: string;
  track_count: number;
  album_count: number;
  artist_count: number;
  total_size_bytes: number;
  cover_track_id: string;
  has_cover: boolean;
  latest_mtime: number;
  track_ids: string[];
}

export interface SqAlbumSearchItem {
  id: string;
  albumName: string;
  artistName: string;
  pic: string;
  plugName: string;
  songCount?: number | null;
  raw: Record<string, any>;
}

export interface Playlist {
  id: string;
  name: string;
  description: string;
  track_ids: string[];
  created_at: number;
  updated_at: number;
}

export interface LyricLine {
  time: number;
  text: string;
}

export interface LibraryStats {
  total_tracks: number;
  lossless_tracks: number;
  lossless_ratio: number;
  total_albums: number;
  total_artists: number;
  total_size_bytes: number;
  last_scan: number;
}

export interface HealthInfo {
  status: string;
  version?: string;
  stats: LibraryStats;
  storage: {
    label: string;
    music_path: string;
    music: { free_gb: number; total_gb: number; free_bytes: number; total_bytes: number };
    data: { free_gb: number; total_gb: number };
  };
  modules: {
    acquire_enabled: boolean;
    subsonic_enabled: boolean;
    lan_share_enabled?: boolean;
    dlna_enabled?: boolean;
  };
  services: {
    acquire: { enabled: boolean; online: boolean; version: string | null; engine?: string };
    subsonic: { enabled: boolean; online: boolean };
  };
}

export interface DuplicateGroup {
  key: string;
  title: string;
  artist: string;
  recommended_keep_id: string;
  items: Track[];
}

export interface SqSearchItem {
  id: string;
  name: string;
  artistName: string;
  albumName: string;
  plugName: string;
  pic?: string;
  duration?: string | number;
  brTypes?: string[];
  raw: Record<string, any>;
}

export interface SqDownloadTask {
  id: number;
  downloadMusicname: string;
  downloadArtistname: string;
  downloadAlbumname: string;
  downloadPlugName: string;
  downloadBrType: string;
  downloadStatus: string;
  downloadMsg?: string;
  downloadTime?: string;
}

export interface BridgeDevice {
  id: string;
  type: 'ipod_classic' | 'fiio_x5iii';
  name: string;
  model: string;
  status: 'ready' | 'driver_error' | 'unmounted';
  drive_letter: string | null;
  firewire_guid: string | null;
  size_bytes: number;
  free_bytes: number;
  track_count: number;
  tracks: Array<{
    ipod_track_id: number;
    title: string;
    artist: string;
    album: string;
    duration: number;
    size_bytes: number;
  }>;
  sync_format: string;
  backups: Array<{ filename: string; path: string; size_bytes: number; mtime: number }>;
  problem: {
    code: string;
    description: string;
    instance_id: string;
    recovery_steps: string[];
  } | null;
}

export interface RemovableCandidate {
  drive_letter: string;
  label: string;
  filesystem: string;
  size_gb: number;
  free_gb: number;
}

export interface BridgeSnapshot {
  devices: BridgeDevice[];
  removable_candidates: RemovableCandidate[];
}

export interface SyncPreview {
  to_add_count: number;
  skipped_count: number;
  transcode_count: number;
  estimated_bytes: number;
  free_bytes: number;
  fits: boolean;
  to_add_ids: string[];
}

export interface SyncProgress {
  running: boolean;
  device_id: string | null;
  stage: string;
  current: number;
  total: number;
  percent: number;
  title: string;
  error: string | null;
  result: Record<string, unknown> | null;
}

export interface LanShareStatus {
  enabled: boolean;
  read_only: boolean;
  webdav_url: string;
  windows_unc: string;
  macos_url: string;
  music_path: string;
}

export interface DlnaStatus {
  enabled: boolean;
  ssdp_active: boolean;
  ssdp_error: string | null;
  friendly_name: string;
  udn: string;
  device_url: string;
  advertise_host: string;
  port: number;
}

export type NavView =
  | 'library'
  | 'coverflow'
  | 'artists'
  | 'albums'
  | 'genres'
  | 'playlists'
  | 'dedup'
  | 'acquire'
  | 'tasks'
  | 'devices';
