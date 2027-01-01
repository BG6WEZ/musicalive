import type {
  AlbumSummary,
  ArtistSummary,
  BridgeSnapshot,
  DlnaStatus,
  DuplicateGroup,
  GenreSummary,
  HealthInfo,
  LanShareStatus,
  LibraryStats,
  LyricLine,
  Playlist,
  SyncPreview,
  SyncProgress,
  Track,
} from '../types';

export const BRIDGE_BASE = 'http://127.0.0.1:19527';
export const BRIDGE_WS = 'ws://127.0.0.1:19527/ws/events';

const TOKEN_STORAGE_KEY = 'musicalive_api_token';
const BRIDGE_TOKEN_STORAGE_KEY = 'musicalive_bridge_token';

function getStoredToken(key: string): string {
  try {
    return localStorage.getItem(key) || '';
  } catch {
    return '';
  }
}

function setStoredToken(key: string, token: string): void {
  try {
    if (token) localStorage.setItem(key, token);
    else localStorage.removeItem(key);
  } catch {
    // ignore storage errors
  }
}

async function jsonFetch<T>(url: string, init?: RequestInit, _retried = false): Promise<T> {
  const isServerApi = url.startsWith('/api/');
  const isBridgeApi = url.startsWith(BRIDGE_BASE);
  const storedToken = isServerApi ? getStoredToken(TOKEN_STORAGE_KEY) : '';
  const storedBridgeToken = isBridgeApi ? getStoredToken(BRIDGE_TOKEN_STORAGE_KEY) : '';
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...((init?.headers as Record<string, string>) || {}),
  };
  if (isServerApi && storedToken && !headers['X-API-Token']) {
    headers['X-API-Token'] = storedToken;
  }
  if (isBridgeApi && storedBridgeToken && !headers['X-Bridge-Token']) {
    headers['X-Bridge-Token'] = storedBridgeToken;
  }

  const res = await fetch(url, {
    ...init,
    headers,
  });
  if (res.status === 401 && isServerApi && !_retried) {
    const entered = window.prompt('服务端启用了 API_TOKEN 保护，请输入访问令牌：', storedToken);
    if (entered !== null && entered.trim()) {
      setStoredToken(TOKEN_STORAGE_KEY, entered.trim());
      return jsonFetch<T>(url, init, true);
    }
  }
  if (res.status === 401 && isBridgeApi && !_retried) {
    const entered = window.prompt(
      '首次同步需要配对本机同步助手。请在系统托盘右键点击「复制配对令牌」并粘贴到此处：',
      storedBridgeToken
    );
    if (entered !== null && entered.trim()) {
      setStoredToken(BRIDGE_TOKEN_STORAGE_KEY, entered.trim());
      return jsonFetch<T>(url, init, true);
    }
  }
  if (!res.ok) {
    const text = await res.text().catch(() => '');
    let detail = text || `HTTP ${res.status}`;
    try {
      const parsed = JSON.parse(text);
      detail = parsed.detail || parsed.msg || detail;
    } catch {
      // keep raw text
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const serverApi = {
  health: () => jsonFetch<HealthInfo>('/api/health'),
  bridgeInfo: () =>
    jsonFetch<{
      available: boolean;
      filename: string;
      size_bytes: number;
      download_url: string | null;
      external: boolean;
    }>('/api/bridge/info'),
  tracks: (params?: { q?: string; album?: string; artist?: string; genre?: string; fmt?: string }) => {
    const sp = new URLSearchParams();
    if (params?.q) sp.set('q', params.q);
    if (params?.album) sp.set('album', params.album);
    if (params?.artist) sp.set('artist', params.artist);
    if (params?.genre) sp.set('genre', params.genre);
    if (params?.fmt) sp.set('fmt', params.fmt);
    const qs = sp.toString();
    return jsonFetch<{ tracks: Track[]; total: number; stats: LibraryStats }>(
      `/api/library/tracks${qs ? `?${qs}` : ''}`
    );
  },
  albums: () => jsonFetch<{ albums: AlbumSummary[]; total: number }>('/api/library/albums'),
  artists: () => jsonFetch<{ artists: ArtistSummary[]; total: number }>('/api/library/artists'),
  genres: () => jsonFetch<{ genres: GenreSummary[]; total: number }>('/api/library/genres'),
  deleteTracks: (track_ids: string[]) =>
    jsonFetch<{ deleted_count: number; deleted_ids: string[]; freed_bytes: number; removed_dirs: string[] }>(
      '/api/library/tracks/delete',
      {
        method: 'POST',
        body: JSON.stringify({ track_ids }),
      }
    ),
  rescan: () => jsonFetch<{ total_tracks: number; elapsed_ms: number }>('/api/library/rescan', { method: 'POST' }),
  lyrics: (trackId: string) => jsonFetch<{ track_id: string; lines: LyricLine[] }>(`/api/lyrics/${trackId}`),
  streamUrl: (trackId: string) => `/api/stream/${trackId}`,
  coverUrl: (trackId: string) => `/api/cover/${trackId}`,

  playlists: () => jsonFetch<{ playlists: Playlist[] }>('/api/playlists'),
  createPlaylist: (name: string, track_ids: string[], description = '') =>
    jsonFetch<{ playlist: Playlist }>('/api/playlists', {
      method: 'POST',
      body: JSON.stringify({ name, track_ids, description }),
    }),
  updatePlaylist: (id: string, patch: Partial<Pick<Playlist, 'name' | 'description' | 'track_ids'>>) =>
    jsonFetch<{ playlist: Playlist }>(`/api/playlists/${id}`, {
      method: 'PUT',
      body: JSON.stringify(patch),
    }),
  deletePlaylist: (id: string) => jsonFetch<{ ok: boolean }>(`/api/playlists/${id}`, { method: 'DELETE' }),

  dedupScan: () =>
    jsonFetch<{ duplicate_groups: DuplicateGroup[]; group_count: number; reclaimable_bytes: number }>(
      '/api/dedup/scan'
    ),
  dedupClean: (track_ids: string[]) =>
    jsonFetch<{ deleted_count: number; freed_bytes: number; removed_dirs: string[] }>('/api/dedup/clean', {
      method: 'POST',
      body: JSON.stringify({ track_ids }),
    }),

  exportDownload: async (payload: {
    track_ids: string[];
    format: string;
    archive_name: string;
    include_lrc: boolean;
  }): Promise<string> => {
    const res = await fetch('/api/export/download', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const text = await res.text().catch(() => '');
      let detail = text || `HTTP ${res.status}`;
      try {
        const parsed = JSON.parse(text);
        detail = parsed.detail || detail;
      } catch {
        // ignore
      }
      throw new Error(detail);
    }
    const headerName = res.headers.get('X-Export-Filename');
    const filename = headerName
      ? decodeURIComponent(headerName)
      : payload.track_ids.length > 1
      ? `${payload.archive_name}.zip`
      : 'track';
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
    return filename;
  },

  acquireSearch: (keyword: string, plugName: string, pageIndex = 1, pageSize = 20) => {
    const sp = new URLSearchParams({
      keyword,
      plugName,
      pageIndex: String(pageIndex),
      pageSize: String(pageSize),
    });
    return jsonFetch<any>(`/api/acquire/search?${sp.toString()}`);
  },
  acquireSearchAlbums: (keyword: string, plugName: string, pageIndex = 1, pageSize = 20) => {
    const sp = new URLSearchParams({
      keyword,
      plugName,
      pageIndex: String(pageIndex),
      pageSize: String(pageSize),
    });
    return jsonFetch<any>(`/api/acquire/search-album?${sp.toString()}`);
  },
  acquireDownloadSong: (payload: Record<string, any>) =>
    jsonFetch<any>('/api/acquire/download', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  acquireDownloadAlbum: (payload: Record<string, any>) =>
    jsonFetch<any>('/api/acquire/download-album', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  acquireImageProxyUrl: (url: string) =>
    `/api/acquire/image-proxy?url=${encodeURIComponent(url)}`,
  acquireParseUrl: (url: string) =>
    jsonFetch<{ cleaned_url: string; original_url: string; result: any }>('/api/acquire/parse-url', {
      method: 'POST',
      body: JSON.stringify({ url }),
    }),
  acquireConfirmUrl: (musicList: any[]) =>
    jsonFetch<any>('/api/acquire/parse-url/confirm', {
      method: 'POST',
      body: JSON.stringify({ musicList }),
    }),
  acquireTasks: (pageIndex = 1, pageSize = 40, status = '') => {
    const sp = new URLSearchParams({
      pageIndex: String(pageIndex),
      pageSize: String(pageSize),
    });
    if (status) sp.set('status', status);
    return jsonFetch<any>(`/api/acquire/tasks?${sp.toString()}`);
  },
  acquireRetryTask: (id: number) => jsonFetch<any>(`/api/acquire/tasks/${id}/retry`, { method: 'POST' }),
  acquireDeleteTask: (id: number) => jsonFetch<any>(`/api/acquire/tasks/${id}`, { method: 'DELETE' }),
  acquireClearSuccess: () => jsonFetch<any>('/api/acquire/tasks/clear-success', { method: 'POST' }),

  shareStatus: () => jsonFetch<LanShareStatus>('/api/share/status'),
  shareToggle: (enabled: boolean, read_only?: boolean) =>
    jsonFetch<LanShareStatus>('/api/share/toggle', {
      method: 'POST',
      body: JSON.stringify({ enabled, ...(read_only !== undefined ? { read_only } : {}) }),
    }),
  dlnaStatus: () => jsonFetch<DlnaStatus>('/api/dlna/status'),
  dlnaToggle: (enabled: boolean) =>
    jsonFetch<DlnaStatus>('/api/dlna/toggle', {
      method: 'POST',
      body: JSON.stringify({ enabled }),
    }),
  shareOpenScriptUrl: () => '/api/share/open-script',
  shareUploadFile: async (relPath: string, file: File): Promise<{ ok: boolean; rel_path: string; size_bytes: number }> => {
    const token = getStoredToken(TOKEN_STORAGE_KEY);
    const headers: Record<string, string> = {};
    if (token) headers['X-API-Token'] = token;
    const res = await fetch(`/api/share/upload?rel_path=${encodeURIComponent(relPath)}`, {
      method: 'PUT',
      headers,
      body: file,
    });
    if (!res.ok) {
      const text = await res.text().catch(() => '');
      let detail = text || `HTTP ${res.status}`;
      try {
        const parsed = JSON.parse(text);
        detail = parsed.detail || detail;
      } catch {
        // ignore
      }
      throw new Error(detail);
    }
    return res.json();
  },
};

export const bridgeApi = {
  health: () => jsonFetch<{ status: string; version: string; ffmpeg_available: boolean }>(`${BRIDGE_BASE}/health`),
  devices: (refresh = false) =>
    jsonFetch<BridgeSnapshot>(`${BRIDGE_BASE}/devices${refresh ? '?refresh=true' : ''}`),
  bindFiio: (drive_letter: string, unbind = false) =>
    jsonFetch<BridgeSnapshot>(`${BRIDGE_BASE}/devices/bind-fiio`, {
      method: 'POST',
      body: JSON.stringify({ drive_letter, unbind }),
    }),
  previewSync: (device_id: string, codec: 'alac' | 'aac', tracks: Track[]) =>
    jsonFetch<SyncPreview>(`${BRIDGE_BASE}/sync/preview`, {
      method: 'POST',
      body: JSON.stringify({ device_id, codec, tracks }),
    }),
  startSync: (payload: {
    device_id: string;
    server_url: string;
    codec: 'alac' | 'aac';
    playlist_name: string;
    tracks: Track[];
  }) =>
    jsonFetch<{ ok: boolean; state: SyncProgress }>(`${BRIDGE_BASE}/sync/start`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  openShareFolder: (webdav_url: string, windows_unc: string) =>
    jsonFetch<{ ok: boolean; opened: string }>(`${BRIDGE_BASE}/share/open`, {
      method: 'POST',
      body: JSON.stringify({ webdav_url, windows_unc }),
    }),
};

export function formatDuration(sec: number): string {
  if (!sec || !Number.isFinite(sec)) return '00:00';
  const s = Math.floor(sec);
  const m = Math.floor(s / 60);
  const r = s % 60;
  return `${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}`;
}

export function formatBytes(bytes: number): string {
  if (!bytes || bytes <= 0) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  let idx = 0;
  let val = bytes;
  while (val >= 1024 && idx < units.length - 1) {
    val /= 1024;
    idx++;
  }
  return `${val.toFixed(idx >= 2 ? 1 : 0)} ${units[idx]}`;
}
