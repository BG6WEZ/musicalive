import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Disc3,
  Download,
  FolderKanban,
  FolderOpen,
  HardDrive,
  Layers,
  Library,
  ListMusic,
  Search,
  Sparkles,
  Tag,
  Usb,
  Users,
} from 'lucide-react';
import type {
  AlbumSummary,
  ArtistSummary,
  BridgeSnapshot,
  GenreSummary,
  HealthInfo,
  LyricLine,
  NavView,
  Playlist,
  SyncProgress,
  Track,
} from './types';
import { BRIDGE_WS, bridgeApi, formatBytes, serverApi } from './api/client';
import { LibraryView, type LibraryFilter } from './components/LibraryView';
import { AlbumsView } from './components/AlbumsView';
import { CatalogGroupView } from './components/CatalogGroupView';
import { CoverFlowView } from './components/CoverFlowView';
import { PlaylistsView } from './components/PlaylistsView';
import { DedupView } from './components/DedupView';
import { AcquireView } from './components/AcquireView';
import { DevicesView } from './components/DevicesView';
import { ContextDock } from './components/ContextDock';
import { PlayerBar } from './components/PlayerBar';
import { ExportModal, type ExportRequest } from './components/ExportModal';
import { LanShareModal } from './components/LanShareModal';

const IDLE_PROGRESS: SyncProgress = {
  running: false,
  device_id: null,
  stage: 'idle',
  current: 0,
  total: 0,
  percent: 0,
  title: '',
  error: null,
  result: null,
};

function looksLikeMusicUrl(input: string): boolean {
  const s = input.trim();
  return /https?:\/\/|y\.qq\.com|music\.163\.com|kuwo\.cn/i.test(s);
}

export default function App() {
  const [view, setView] = useState<NavView>('library');
  const [commandInput, setCommandInput] = useState('');
  const [acquireQuery, setAcquireQuery] = useState('');
  const [acquireUrl, setAcquireUrl] = useState('');

  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [tracks, setTracks] = useState<Track[]>([]);
  const [albums, setAlbums] = useState<AlbumSummary[]>([]);
  const [artists, setArtists] = useState<ArtistSummary[]>([]);
  const [genres, setGenres] = useState<GenreSummary[]>([]);
  const [playlists, setPlaylists] = useState<Playlist[]>([]);
  const [loading, setLoading] = useState(true);
  const [rescanning, setRescanning] = useState(false);
  const [activeFilter, setActiveFilter] = useState<LibraryFilter | null>(null);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());

  // Persistent Audio Engine
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [queue, setQueue] = useState<Track[]>([]);
  const [currentTrack, setCurrentTrack] = useState<Track | null>(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [volume, setVolume] = useState(0.85);
  const [loopOne, setLoopOne] = useState(false);
  const [lyrics, setLyrics] = useState<LyricLine[]>([]);

  // Right Dock & Windows Bridge
  const [dockTab, setDockTab] = useState<'sync' | 'lyrics'>('sync');
  const [dockOverlay, setDockOverlay] = useState(false);
  const [dockFlash, setDockFlash] = useState(false);
  const [bridgeOnline, setBridgeOnline] = useState(false);
  const [ffmpegAvailable, setFfmpegAvailable] = useState(false);
  const [bridgeSnap, setBridgeSnap] = useState<BridgeSnapshot>({ devices: [], removable_candidates: [] });
  const [selectedDeviceId, setSelectedDeviceId] = useState('');
  const [activePlaylistIdForSync, setActivePlaylistIdForSync] = useState('');
  const [syncProgress, setSyncProgress] = useState<SyncProgress>(IDLE_PROGRESS);

  // Toast, Export & LAN Share Modal
  const [toast, setToast] = useState<{ msg: string; err: boolean } | null>(null);
  const [exportReq, setExportReq] = useState<ExportRequest | null>(null);
  const [shareModalOpen, setShareModalOpen] = useState(false);
  const [lanShareEnabled, setLanShareEnabled] = useState(false);
  const notify = useCallback((msg: string, isErr = false) => {
    setToast({ msg, err: isErr });
  }, []);

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 4200);
    return () => clearTimeout(t);
  }, [toast]);

  const loadLibrary = useCallback(async () => {
    try {
      const [h, tr, al, ar, gn, pl] = await Promise.all([
        serverApi.health(),
        serverApi.tracks(),
        serverApi.albums(),
        serverApi.artists(),
        serverApi.genres(),
        serverApi.playlists(),
      ]);
      setHealth(h);
      setLanShareEnabled(Boolean(h.modules.lan_share_enabled));
      setTracks(tr.tracks);
      setAlbums(al.albums);
      setArtists(ar.artists);
      setGenres(gn.genres);
      setPlaylists(pl.playlists);
      if (tr.tracks.length > 0) {
        setQueue((prev) => (prev.length === 0 ? tr.tracks : prev));
        setCurrentTrack((prev) => prev ?? tr.tracks[0]);
      } else {
        setCurrentTrack(null);
      }
    } catch (err: any) {
      notify(`加载曲库失败：${err.message}`, true);
    } finally {
      setLoading(false);
    }
  }, [notify]);

  useEffect(() => {
    loadLibrary();
  }, [loadLibrary]);

  // Windows Local Bridge WebSocket + Auto-Reconnect
  useEffect(() => {
    let ws: WebSocket | null = null;
    let timer: ReturnType<typeof setTimeout> | null = null;
    let closed = false;

    const connect = () => {
      if (closed) return;
      try {
        ws = new WebSocket(BRIDGE_WS);
        ws.onopen = async () => {
          setBridgeOnline(true);
          try {
            const h = await bridgeApi.health();
            setFfmpegAvailable(h.ffmpeg_available);
          } catch {
            // ignore
          }
        };
        ws.onmessage = (ev) => {
          try {
            const msg = JSON.parse(ev.data);
            if (msg.event === 'devices' && msg.data) {
              setBridgeSnap(msg.data);
              if (msg.data.devices?.length) {
                setSelectedDeviceId((prev) =>
                  prev && msg.data.devices.some((d: any) => d.id === prev)
                    ? prev
                    : msg.data.devices[0].id
                );
              }
            } else if (msg.event === 'sync_progress' && msg.data) {
              setSyncProgress(msg.data);
            }
          } catch {
            // ignore malformed
          }
        };
        ws.onclose = () => {
          setBridgeOnline(false);
          if (!closed) {
            timer = setTimeout(connect, 4000);
          }
        };
        ws.onerror = () => {
          ws?.close();
        };
      } catch {
        setBridgeOnline(false);
        if (!closed) timer = setTimeout(connect, 5000);
      }
    };

    connect();
    return () => {
      closed = true;
      if (timer) clearTimeout(timer);
      ws?.close();
    };
  }, []);

  // Load lyrics whenever current track changes
  useEffect(() => {
    if (!currentTrack) {
      setLyrics([]);
      return;
    }
    serverApi
      .lyrics(currentTrack.id)
      .then((res) => setLyrics(res.lines || []))
      .catch(() => setLyrics([]));
  }, [currentTrack?.id]);

  // Audio volume sync
  useEffect(() => {
    if (audioRef.current) {
      audioRef.current.volume = volume;
    }
  }, [volume]);

  const triggerDockAck = useCallback(() => {
    setDockFlash(true);
    setTimeout(() => setDockFlash(false), 320);
  }, []);

  const handleTogglePlay = useCallback(() => {
    const audio = audioRef.current;
    if (!audio) return;
    const target = currentTrack || tracks[0];
    if (!target) return;
    if (!audio.src || !audio.src.includes(`/api/stream/${target.id}`)) {
      setCurrentTrack(target);
      if (queue.length === 0) setQueue(tracks);
      audio.src = serverApi.streamUrl(target.id);
      audio.play().catch((err) => notify(`无法播放音频：${err.message}`, true));
      return;
    }
    if (isPlaying) audio.pause();
    else audio.play().catch((err) => notify(`无法播放音频：${err.message}`, true));
  }, [currentTrack, tracks, queue.length, isPlaying, notify]);

  const handlePlayTrack = useCallback(
    (track: Track, list: Track[]) => {
      const audio = audioRef.current;
      if (!audio) return;
      if (currentTrack?.id === track.id && audio.src.includes(`/api/stream/${track.id}`)) {
        if (isPlaying) {
          audio.pause();
        } else {
          audio.play().catch(() => {});
        }
        return;
      }
      setQueue(list);
      setCurrentTrack(track);
      audio.src = serverApi.streamUrl(track.id);
      audio.play().catch((err) => notify(`无法播放音频：${err.message}`, true));
    },
    [currentTrack?.id, isPlaying, notify]
  );

  const playOffset = useCallback(
    (delta: number) => {
      if (!currentTrack || queue.length === 0) return;
      const idx = queue.findIndex((t) => t.id === currentTrack.id);
      const nextIdx = (idx + delta + queue.length) % queue.length;
      handlePlayTrack(queue[nextIdx], queue);
    },
    [currentTrack, queue, handlePlayTrack]
  );

  const acquireEnabled = health?.modules.acquire_enabled ?? false;
  const subsonicEnabled = health?.modules.subsonic_enabled ?? false;
  const musicDisplayPath = health?.storage.music_path || '/music';

  const handleDeleteTracks = useCallback(
    async (trackIds: string[], label: string) => {
      if (trackIds.length === 0) return;
      const ok = window.confirm(
        `确定要永久删除 ${label} 吗？\n\n将从 ${musicDisplayPath} 中删除对应音频文件及同名 .lrc 歌词文件，此操作不可撤销。`
      );
      if (!ok) return;
      try {
        const res = await serverApi.deleteTracks(trackIds);
        const deletedSet = new Set(res.deleted_ids || trackIds);
        setSelectedIds((prev) => {
          const next = new Set(prev);
          deletedSet.forEach((id) => next.delete(id));
          return next;
        });
        if (currentTrack && deletedSet.has(currentTrack.id)) {
          audioRef.current?.pause();
          setIsPlaying(false);
          setCurrentTrack(null);
        }
        await loadLibrary();
        notify(`已删除 ${res.deleted_count} 首曲目，释放 ${formatBytes(res.freed_bytes)}`);
      } catch (err: any) {
        notify(`删除失败：${err.message}`, true);
      }
    },
    [currentTrack, loadLibrary, musicDisplayPath, notify]
  );

  const filteredTracks = useMemo(() => {
    let list = tracks;
    if (activeFilter) {
      if (activeFilter.type === 'album') {
        list = list.filter((t) => t.album === activeFilter.value);
      } else if (activeFilter.type === 'artist') {
        list = list.filter((t) => t.artist === activeFilter.value);
      } else if (activeFilter.type === 'genre') {
        list = list.filter((t) => (t.genre || '未分类') === activeFilter.value);
      }
    }
    const q = commandInput.trim().toLowerCase();
    if (q && !looksLikeMusicUrl(q) && view === 'library') {
      list = list.filter(
        (t) =>
          t.title.toLowerCase().includes(q) ||
          t.artist.toLowerCase().includes(q) ||
          t.album.toLowerCase().includes(q) ||
          (t.genre || '').toLowerCase().includes(q)
      );
    }
    return list;
  }, [tracks, activeFilter, commandInput, view]);

  const handleCommandSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const val = commandInput.trim();
    if (!acquireEnabled) {
      setView('library');
      return;
    }
    if (!val) {
      setView('acquire');
      return;
    }
    if (looksLikeMusicUrl(val)) {
      setAcquireUrl(val);
      setView('acquire');
    } else {
      setAcquireQuery(val);
      setView('acquire');
    }
  };

  const ipodDev = bridgeSnap.devices.find((d) => d.type === 'ipod_classic') || null;
  const fiioDev = bridgeSnap.devices.find((d) => d.type === 'fiio_x5iii') || null;

  const isUrlInput = looksLikeMusicUrl(commandInput);

  return (
    <div className="app-shell">
      <audio
        ref={audioRef}
        onPlay={() => setIsPlaying(true)}
        onPause={() => setIsPlaying(false)}
        onTimeUpdate={(e) => setCurrentTime(e.currentTarget.currentTime)}
        onLoadedMetadata={(e) => setDuration(e.currentTarget.duration)}
        onEnded={() => {
          if (loopOne && audioRef.current) {
            audioRef.current.currentTime = 0;
            audioRef.current.play().catch(() => {});
          } else {
            playOffset(1);
          }
        }}
      />

      {/* Top Command Bar */}
      <header className="topbar">
        <button type="button" className="brand-btn" onClick={() => { setActiveFilter(null); setView('library'); }}>
          <Disc3 size={20} strokeWidth={2} />
          <span>MUSICALIVE</span>
        </button>

        <form className="command-form" onSubmit={handleCommandSubmit}>
          <div className="command-input-wrap">
            <Search size={15} className="command-input-icon" />
            <input
              className="command-input"
              placeholder={
                acquireEnabled
                  ? '筛选本地曲库，或输入歌名 / 粘贴 QQ·网易云歌单链接直接采集…'
                  : '筛选本地曲库（歌名 / 歌手 / 专辑 / 风格）…'
              }
              value={commandInput}
              onChange={(e) => setCommandInput(e.target.value)}
            />
          </div>
          {acquireEnabled && (
            <button type="submit" className="btn btn-primary">
              {isUrlInput ? '解析下载' : '全网搜歌'}
            </button>
          )}
        </form>

        <button
          type="button"
          className={`mobile-device-btn${
            ipodDev?.status === 'ready' || fiioDev?.status === 'ready'
              ? ' ready'
              : ipodDev
              ? ' warn'
              : ''
          }`}
          onClick={() => {
            if (ipodDev) setSelectedDeviceId(ipodDev.id);
            setDockTab('sync');
            setDockOverlay(true);
            triggerDockAck();
          }}
          aria-label="打开便携设备同步"
          title="便携设备同步"
        >
          <Usb size={14} />
          <span className="status-dot" />
        </button>

        <div className="device-capsules">
          <button
            type="button"
            className={`capsule${lanShareEnabled ? ' ready' : ''}`}
            onClick={() => setShareModalOpen(true)}
            title="一键开启局域网共享文件夹，直接拷入或拷出音频"
          >
            <span className="status-dot" />
            <FolderOpen size={13} />
            {lanShareEnabled ? '共享与串流' : '局域网共享 / 串流'}
          </button>

          <button
            type="button"
            className={`capsule${
              ipodDev?.status === 'ready'
                ? ' ready'
                : ipodDev
                ? ' warn'
                : ''
            }`}
            onClick={() => {
              if (ipodDev) setSelectedDeviceId(ipodDev.id);
              setDockTab('sync');
              setDockOverlay((v) => !v);
              triggerDockAck();
            }}
            title="点击打开 iPod Classic 同步面板"
          >
            <span className="status-dot" />
            {ipodDev?.status === 'ready'
              ? `iPod Classic (${ipodDev.drive_letter})`
              : ipodDev
              ? `iPod 驱动异常 (${ipodDev.problem?.code || 'Code 10'})`
              : bridgeOnline
              ? 'iPod 未连接'
              : '同步助手离线'}
          </button>

          <button
            type="button"
            className={`capsule${fiioDev?.status === 'ready' ? ' ready' : ''}`}
            onClick={() => {
              if (fiioDev) {
                setSelectedDeviceId(fiioDev.id);
                setDockTab('sync');
                setDockOverlay((v) => !v);
              } else {
                setView('devices');
              }
            }}
            title="点击查看飞傲 X5 III 同步状态"
          >
            <span className="status-dot" />
            {fiioDev?.status === 'ready' ? `飞傲 X5 III (${fiioDev.drive_letter})` : '飞傲 X5 III 未连接'}
          </button>
        </div>
      </header>

      {/* Left Directory Rail */}
      <nav className="nav-rail" aria-label="主导航">
        <div>
          <div className="nav-group-label">无损曲库</div>
          <div className="nav-list">
            <button
              type="button"
              className={`nav-item${view === 'library' ? ' active' : ''}`}
              onClick={() => { setActiveFilter(null); setView('library'); }}
            >
              <Library size={15} strokeWidth={1.8} />
              <span>唱片与曲目</span>
              <span className="nav-count">{tracks.length}</span>
            </button>
            <button
              type="button"
              className={`nav-item${view === 'coverflow' ? ' active' : ''}`}
              onClick={() => setView('coverflow')}
            >
              <Layers size={15} strokeWidth={1.8} />
              <span>Cover Flow</span>
              <span className="nav-count">{albums.length}</span>
            </button>
            <button
              type="button"
              className={`nav-item${view === 'artists' ? ' active' : ''}`}
              onClick={() => setView('artists')}
            >
              <Users size={15} strokeWidth={1.8} />
              <span>按歌手</span>
              <span className="nav-count">{artists.length}</span>
            </button>
            <button
              type="button"
              className={`nav-item${view === 'albums' ? ' active' : ''}`}
              onClick={() => setView('albums')}
            >
              <Disc3 size={15} strokeWidth={1.8} />
              <span>按专辑</span>
              <span className="nav-count">{albums.length}</span>
            </button>
            <button
              type="button"
              className={`nav-item${view === 'genres' ? ' active' : ''}`}
              onClick={() => setView('genres')}
            >
              <Tag size={15} strokeWidth={1.8} />
              <span>按风格</span>
              <span className="nav-count">{genres.length}</span>
            </button>
            <button
              type="button"
              className={`nav-item${view === 'playlists' ? ' active' : ''}`}
              onClick={() => setView('playlists')}
            >
              <ListMusic size={15} strokeWidth={1.8} />
              <span>精选歌单</span>
              <span className="nav-count">{playlists.length}</span>
            </button>
            <button
              type="button"
              className={`nav-item${view === 'dedup' ? ' active' : ''}`}
              onClick={() => setView('dedup')}
            >
              <Sparkles size={15} strokeWidth={1.8} />
              <span>去重与整理</span>
            </button>
          </div>
        </div>

        {acquireEnabled && (
          <div>
            <div className="nav-group-label">在线采集</div>
            <div className="nav-list">
              <button
                type="button"
                className={`nav-item${view === 'acquire' ? ' active' : ''}`}
                onClick={() => setView('acquire')}
              >
                <Search size={15} strokeWidth={1.8} />
                <span>搜歌与歌单解析</span>
              </button>
              <button
                type="button"
                className={`nav-item${view === 'tasks' ? ' active' : ''}`}
                onClick={() => setView('tasks')}
              >
                <Download size={15} strokeWidth={1.8} />
                <span>下载任务队列</span>
              </button>
            </div>
          </div>
        )}

        <div>
          <div className="nav-group-label">便携设备</div>
          <div className="nav-list">
            <button
              type="button"
              className={`nav-item${view === 'devices' ? ' active' : ''}`}
              onClick={() => setView('devices')}
            >
              <Usb size={15} strokeWidth={1.8} />
              <span>iPod / 飞傲管理</span>
              <span className="nav-count">{bridgeSnap.devices.length}</span>
            </button>
          </div>
        </div>

        <div className="rail-footer">
          <div className="rail-stat-row">
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
              <HardDrive size={13} />
              {health?.storage.label || '曲库存储'}
            </span>
            <span className="mono">{health ? `${health.storage.music.free_gb} GB` : '—'}</span>
          </div>
          {subsonicEnabled && (
            <div className="rail-stat-row">
              <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                <FolderKanban size={13} />
                OpenSubsonic
              </span>
              <span className="mono" style={{ color: health?.services.subsonic.online ? 'var(--state-ok)' : 'var(--ink-muted)' }}>
                {health?.services.subsonic.online ? '内置在线' : '未就绪'}
              </span>
            </div>
          )}
          {acquireEnabled && (
            <div className="rail-stat-row">
              <span>采集引擎</span>
              <span className="mono" style={{ color: health?.services.acquire.online ? 'var(--state-ok)' : 'var(--ink-muted)' }}>
                {health?.services.acquire.online ? `v${health.services.acquire.version || '3.2'}` : '离线'}
              </span>
            </div>
          )}
        </div>
      </nav>

      {/* Main In-Place Workspace */}
      <main className="workspace">
        {view === 'library' && (
          <LibraryView
            tracks={filteredTracks}
            loading={loading}
            activeFilter={activeFilter}
            onClearFilter={() => setActiveFilter(null)}
            onSwitchView={(v) => {
              if (v === 'library') setActiveFilter(null);
              setView(v);
            }}
            currentTrackId={currentTrack?.id || null}
            isPlaying={isPlaying}
            onPlayTrack={handlePlayTrack}
            selectedIds={selectedIds}
            onToggleSelect={(id) =>
              setSelectedIds((prev) => {
                const next = new Set(prev);
                if (next.has(id)) next.delete(id);
                else next.add(id);
                return next;
              })
            }
            onSelectAll={(ids) => setSelectedIds(new Set(ids))}
            onRescan={async () => {
              setRescanning(true);
              try {
                const r = await serverApi.rescan();
                await loadLibrary();
                notify(`曲库扫描完成，共索引 ${r.total_tracks} 首（${r.elapsed_ms} ms）`);
              } catch (err: any) {
                notify(`扫描失败：${err.message}`, true);
              } finally {
                setRescanning(false);
              }
            }}
            rescanning={rescanning}
            onSyncSelected={() => {
              setActivePlaylistIdForSync('');
              setDockTab('sync');
              setDockOverlay(true);
            }}
            onCreatePlaylistFromSelected={async () => {
              const name = `精选合集 (${selectedIds.size}首)`;
              try {
                await serverApi.createPlaylist(name, Array.from(selectedIds));
                await loadLibrary();
                setSelectedIds(new Set());
                setView('playlists');
                notify(`已创建歌单「${name}」`);
              } catch (err: any) {
                notify(`创建歌单失败：${err.message}`, true);
              }
            }}
            onExportTracks={(title, trackIds, archiveName) =>
              setExportReq({ title, trackIds, archiveName })
            }
            onDeleteTracks={handleDeleteTracks}
            searchQuery={looksLikeMusicUrl(commandInput) ? '' : commandInput.trim()}
            musicPath={musicDisplayPath}
          />
        )}

        {view === 'coverflow' && (
          <CoverFlowView
            albums={albums}
            allTracks={tracks}
            currentTrackId={currentTrack?.id || null}
            isPlaying={isPlaying}
            onPlayTrack={handlePlayTrack}
            onExportAlbum={(alb) =>
              setExportReq({
                title: `下载专辑：${alb.album}`,
                trackIds: alb.track_ids,
                archiveName: `${alb.artist} - ${alb.album}`,
              })
            }
            onOpenAlbumDetail={(albName) => {
              setActiveFilter({ type: 'album', value: albName });
              setView('library');
            }}
          />
        )}

        {view === 'artists' && (
          <CatalogGroupView
            kind="artists"
            items={artists}
            loading={loading}
            onSelect={(name) => {
              setActiveFilter({ type: 'artist', value: name });
              setView('library');
            }}
            onExportGroup={(name, trackIds) =>
              setExportReq({
                title: `下载歌手全部曲目：${name}`,
                trackIds,
                archiveName: name,
              })
            }
          />
        )}

        {view === 'albums' && (
          <AlbumsView
            albums={albums}
            loading={loading}
            onSelectAlbum={(alb) => {
              setActiveFilter({ type: 'album', value: alb });
              setView('library');
            }}
            onExportAlbum={(alb) =>
              setExportReq({
                title: `下载专辑：${alb.album}`,
                trackIds: alb.track_ids,
                archiveName: `${alb.artist} - ${alb.album}`,
              })
            }
          />
        )}

        {view === 'genres' && (
          <CatalogGroupView
            kind="genres"
            items={genres}
            loading={loading}
            onSelect={(name) => {
              setActiveFilter({ type: 'genre', value: name });
              setView('library');
            }}
            onExportGroup={(name, trackIds) =>
              setExportReq({
                title: `下载风格全部曲目：${name}`,
                trackIds,
                archiveName: `风格_${name}`,
              })
            }
          />
        )}

        {view === 'playlists' && (
          <PlaylistsView
            playlists={playlists}
            allTracks={tracks}
            onCreatePlaylist={async (name, trackIds, description) => {
              await serverApi.createPlaylist(name, trackIds, description);
              await loadLibrary();
              notify(`歌单「${name}」已创建`);
            }}
            onUpdatePlaylist={async (id, patch) => {
              await serverApi.updatePlaylist(id, patch);
              await loadLibrary();
              notify('歌单已更新');
            }}
            onDeletePlaylist={async (id) => {
              await serverApi.deletePlaylist(id);
              await loadLibrary();
              notify('歌单已删除');
            }}
            onPlayTrack={handlePlayTrack}
            onSyncPlaylist={(pl) => {
              setActivePlaylistIdForSync(pl.id);
              setDockTab('sync');
              setDockOverlay(true);
            }}
            onExportPlaylist={(pl) =>
              setExportReq({
                title: `下载歌单：${pl.name}`,
                trackIds: pl.track_ids,
                archiveName: pl.name,
              })
            }
          />
        )}

        {view === 'dedup' && (
          <DedupView onNotify={notify} onLibraryChanged={loadLibrary} />
        )}

        {(view === 'acquire' || view === 'tasks') && (
          <AcquireView
            mode={view}
            acquireEnabled={acquireEnabled}
            initialQuery={acquireQuery}
            initialUrl={acquireUrl}
            onNotify={notify}
            onLibraryChanged={loadLibrary}
            onSwitchToTasks={() => setView('tasks')}
          />
        )}

        {view === 'devices' && (
          <DevicesView
            bridgeOnline={bridgeOnline}
            ffmpegAvailable={ffmpegAvailable}
            devices={bridgeSnap.devices}
            removableCandidates={bridgeSnap.removable_candidates}
            onRefresh={async () => {
              try {
                const snap = await bridgeApi.devices(true);
                setBridgeSnap(snap);
                notify(`刷新完成，当前检测到 ${snap.devices.length} 台设备`);
              } catch {
                notify('本地同步桥接助手未运行', true);
              }
            }}
            onBindFiio={async (dl, unbind = false) => {
              try {
                const snap = await bridgeApi.bindFiio(dl, unbind);
                setBridgeSnap(snap);
                notify(unbind ? `已解除 ${dl} 绑定` : `已将 ${dl} 绑定为飞傲 X5 III 同步盘`);
              } catch (err: any) {
                notify(`绑定失败：${err.message}`, true);
              }
            }}
            onSelectDeviceForSync={(devId) => {
              setSelectedDeviceId(devId);
              setDockTab('sync');
              setDockOverlay(true);
            }}
          />
        )}
      </main>

      {/* Right Context Dock */}
      <ContextDock
        activeTab={dockTab}
        onTabChange={setDockTab}
        openOverlay={dockOverlay}
        dockFlash={dockFlash}
        onCloseOverlay={() => setDockOverlay(false)}
        bridgeOnline={bridgeOnline}
        devices={bridgeSnap.devices}
        selectedDeviceId={selectedDeviceId}
        onSelectDeviceId={setSelectedDeviceId}
        allTracks={tracks}
        selectedTrackIds={selectedIds}
        playlists={playlists}
        activePlaylistIdForSync={activePlaylistIdForSync}
        onChangeSyncPlaylist={setActivePlaylistIdForSync}
        syncProgress={syncProgress}
        onNotify={notify}
        currentTrack={currentTrack}
        lyrics={lyrics}
        currentTime={currentTime}
        onSeek={(sec) => {
          if (audioRef.current) {
            audioRef.current.currentTime = sec;
            setCurrentTime(sec);
          }
        }}
      />

      {/* Persistent Bottom Lossless Player */}
      <PlayerBar
        track={currentTrack}
        isPlaying={isPlaying}
        currentTime={currentTime}
        duration={duration}
        volume={volume}
        loopOne={loopOne}
        onTogglePlay={handleTogglePlay}
        onPrev={() => playOffset(-1)}
        onNext={() => playOffset(1)}
        onSeek={(sec) => {
          if (audioRef.current) {
            audioRef.current.currentTime = sec;
            setCurrentTime(sec);
          }
        }}
        onVolumeChange={setVolume}
        onToggleLoop={() => setLoopOne((v) => !v)}
        onOpenLyrics={() => {
          setDockTab('lyrics');
          setDockOverlay((v) => !v);
        }}
      />

      <ExportModal
        request={exportReq}
        onClose={() => setExportReq(null)}
        onNotify={notify}
      />

      <LanShareModal
        open={shareModalOpen}
        bridgeOnline={bridgeOnline}
        onClose={() => setShareModalOpen(false)}
        onStatusChanged={setLanShareEnabled}
        onLibraryChanged={loadLibrary}
        onNotify={notify}
      />

      {toast && <div className={`toast${toast.err ? ' error' : ''}`}>{toast.msg}</div>}
    </div>
  );
}
