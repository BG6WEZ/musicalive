import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Copy,
  FileText,
  RefreshCw,
  ShieldCheck,
  UploadCloud,
  Usb,
  X,
} from 'lucide-react';
import type {
  BridgeDevice,
  LyricLine,
  Playlist,
  SyncPreview,
  SyncProgress,
  Track,
} from '../types';
import { bridgeApi, formatBytes } from '../api/client';
import { CoverArt } from './CoverArt';

interface Props {
  activeTab: 'sync' | 'lyrics';
  onTabChange: (tab: 'sync' | 'lyrics') => void;
  openOverlay: boolean;
  dockFlash: boolean;
  onCloseOverlay: () => void;
  bridgeOnline: boolean;
  devices: BridgeDevice[];
  selectedDeviceId: string;
  onSelectDeviceId: (id: string) => void;
  allTracks: Track[];
  selectedTrackIds: Set<string>;
  playlists: Playlist[];
  activePlaylistIdForSync: string;
  onChangeSyncPlaylist: (pid: string) => void;
  syncProgress: SyncProgress;
  onNotify: (msg: string, isErr?: boolean) => void;
  currentTrack: Track | null;
  lyrics: LyricLine[];
  currentTime: number;
  onSeek: (sec: number) => void;
}

export const ContextDock: React.FC<Props> = ({
  activeTab,
  onTabChange,
  openOverlay,
  dockFlash,
  onCloseOverlay,
  bridgeOnline,
  devices,
  selectedDeviceId,
  onSelectDeviceId,
  allTracks,
  selectedTrackIds,
  playlists,
  activePlaylistIdForSync,
  onChangeSyncPlaylist,
  syncProgress,
  onNotify,
  currentTrack,
  lyrics,
  currentTime,
  onSeek,
}) => {
  const [syncScope, setSyncScope] = useState<'all' | 'selected' | 'playlist'>('all');
  const [codec, setCodec] = useState<'alac' | 'aac'>('alac');
  const [preview, setPreview] = useState<SyncPreview | null>(null);
  const [previewing, setPreviewing] = useState(false);
  const activeLyricRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    if (activePlaylistIdForSync) {
      setSyncScope('playlist');
    }
  }, [activePlaylistIdForSync]);

  useEffect(() => {
    if (selectedTrackIds.size > 0 && !activePlaylistIdForSync) {
      setSyncScope('selected');
    }
  }, [selectedTrackIds.size]);

  const activeDevice = useMemo(() => {
    return devices.find((d) => d.id === selectedDeviceId) || devices[0] || null;
  }, [devices, selectedDeviceId]);

  const targetTracks = useMemo(() => {
    if (syncScope === 'selected' && selectedTrackIds.size > 0) {
      return allTracks.filter((t) => selectedTrackIds.has(t.id));
    }
    if (syncScope === 'playlist' && activePlaylistIdForSync) {
      const pl = playlists.find((p) => p.id === activePlaylistIdForSync);
      if (pl) {
        const set = new Set(pl.track_ids);
        return allTracks.filter((t) => set.has(t.id));
      }
    }
    return allTracks;
  }, [syncScope, selectedTrackIds, activePlaylistIdForSync, playlists, allTracks]);

  const runPreview = async () => {
    if (!activeDevice || activeDevice.status !== 'ready') {
      setPreview(null);
      return;
    }
    setPreviewing(true);
    try {
      const res = await bridgeApi.previewSync(activeDevice.id, codec, targetTracks);
      setPreview(res);
    } catch {
      setPreview(null);
    } finally {
      setPreviewing(false);
    }
  };

  const targetTrackSig = useMemo(() => targetTracks.map((t) => t.id).join(','), [targetTracks]);

  useEffect(() => {
    if (activeTab === 'sync' && bridgeOnline && activeDevice?.status === 'ready') {
      runPreview();
    } else {
      setPreview(null);
    }
  }, [activeTab, bridgeOnline, activeDevice?.id, activeDevice?.status, codec, targetTrackSig]);

  const activeLyricIndex = useMemo(() => {
    let idx = -1;
    for (let i = 0; i < lyrics.length; i++) {
      if (lyrics[i].time <= currentTime + 0.15) idx = i;
      else break;
    }
    return idx;
  }, [lyrics, currentTime]);

  useEffect(() => {
    if (activeTab === 'lyrics' && activeLyricRef.current) {
      activeLyricRef.current.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
  }, [activeLyricIndex, activeTab]);

  const handleStartSync = async () => {
    if (!activeDevice || activeDevice.status !== 'ready') return;
    const plName =
      syncScope === 'playlist'
        ? playlists.find((p) => p.id === activePlaylistIdForSync)?.name || 'MusicAlive'
        : 'MusicAlive 曲库';
    try {
      await bridgeApi.startSync({
        device_id: activeDevice.id,
        server_url: window.location.origin,
        codec,
        playlist_name: plName,
        tracks: targetTracks,
      });
      onNotify(`已启动同步至 ${activeDevice.name}（共 ${targetTracks.length} 首待检查）`);
    } catch (err: any) {
      onNotify(`启动同步失败：${err.message}`, true);
    }
  };

  const bridgeCmd = `powershell -ExecutionPolicy Bypass -File ".\\bridge\\start-bridge.ps1"`;

  return (
    <>
      <div
        className={`dock-backdrop${openOverlay ? ' visible' : ''}`}
        onClick={onCloseOverlay}
        aria-hidden="true"
      />
      <aside className={`context-dock${openOverlay ? ' open-overlay' : ''}${dockFlash ? ' dock-flash' : ''}`}>
        <div className="dock-tabs">
          <button
            type="button"
            className={`dock-tab${activeTab === 'sync' ? ' active' : ''}`}
            onClick={() => onTabChange('sync')}
          >
            <Usb size={14} />
            设备同步
          </button>
          <button
            type="button"
            className={`dock-tab${activeTab === 'lyrics' ? ' active' : ''}`}
            onClick={() => onTabChange('lyrics')}
          >
            <FileText size={14} />
            实时歌词
          </button>
          <button
            type="button"
            className="icon-btn dock-close-btn"
            onClick={onCloseOverlay}
            aria-label="关闭侧边面板"
            title="关闭面板"
          >
            <X size={16} />
          </button>
        </div>

      <div className="dock-body">
        {activeTab === 'sync' ? (
          <>
            {!bridgeOnline ? (
              <div className="info-block warn-block">
                <div style={{ fontWeight: 700 }}>本地同步桥接助手未连接</div>
                <div style={{ lineHeight: 1.6 }}>
                  在 Windows 上运行下方脚本，插上 iPod Classic 或飞傲 X5 III 即可自动识别并一键同步：
                </div>
                <div
                  className="mono"
                  style={{
                    background: 'rgba(255,255,255,0.75)',
                    padding: 8,
                    borderRadius: 4,
                    fontSize: 11,
                    wordBreak: 'break-all',
                  }}
                >
                  {bridgeCmd}
                </div>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => {
                    navigator.clipboard?.writeText(bridgeCmd);
                    onNotify('已复制桥接助手启动命令');
                  }}
                >
                  <Copy size={13} />
                  复制启动命令
                </button>
              </div>
            ) : devices.length === 0 ? (
              <div className="info-block">
                <div style={{ fontWeight: 700 }}>等待 USB 播放器接入</div>
                <div style={{ color: 'var(--ink-secondary)', lineHeight: 1.6 }}>
                  桥接助手已就绪（127.0.0.1:19527）。请通过 USB 连接 iPod Classic 或飞傲 X5 III（或其 TF 卡读卡器），此处会自动切换为同步控制台。
                </div>
              </div>
            ) : (
              <>
                {devices.length > 1 && (
                  <select
                    className="field-select"
                    value={activeDevice?.id || ''}
                    onChange={(e) => onSelectDeviceId(e.target.value)}
                  >
                    {devices.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.name} ({d.status === 'ready' ? d.drive_letter : d.problem?.code || '未就绪'})
                      </option>
                    ))}
                  </select>
                )}

                {activeDevice && (
                  <div className={`info-block${activeDevice.status !== 'ready' ? ' warn-block' : ''}`}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <strong>{activeDevice.name}</strong>
                      <span className="mono" style={{ fontSize: 11 }}>
                        {activeDevice.drive_letter || '未出盘符'}
                      </span>
                    </div>
                    <div style={{ color: 'var(--ink-secondary)' }}>{activeDevice.model}</div>
                    {activeDevice.firewire_guid && (
                      <div className="mono" style={{ fontSize: 11 }}>
                        GUID: {activeDevice.firewire_guid}
                      </div>
                    )}
                    {activeDevice.status === 'ready' ? (
                      <div className="mono" style={{ fontSize: 11 }}>
                        已有 {activeDevice.track_count} 首 · 剩余 {formatBytes(activeDevice.free_bytes)}
                      </div>
                    ) : (
                      <div style={{ marginTop: 4, lineHeight: 1.6 }}>
                        <div style={{ fontWeight: 700, display: 'flex', alignItems: 'center', gap: 4 }}>
                          <AlertTriangle size={13} />
                          {activeDevice.problem?.description || '设备未就绪'}
                        </div>
                        <div style={{ marginTop: 4 }}>
                          建议换插主板 USB 2.0 接口或长按 Menu + 中间键重启 iPod，出盘符后此处自动解锁同步按钮。
                        </div>
                      </div>
                    )}
                  </div>
                )}

                <div className="info-block">
                  <div style={{ fontWeight: 600 }}>同步内容来源</div>
                  <select
                    className="field-select"
                    value={syncScope}
                    onChange={(e) => {
                      const next = e.target.value as 'all' | 'selected' | 'playlist';
                      setSyncScope(next);
                      if (next === 'playlist' && !activePlaylistIdForSync && playlists.length > 0) {
                        onChangeSyncPlaylist(playlists[0].id);
                      }
                    }}
                  >
                    <option value="all">全部无损曲库（{allTracks.length} 首）</option>
                    <option value="selected" disabled={selectedTrackIds.size === 0}>
                      当前勾选曲目（{selectedTrackIds.size} 首）
                    </option>
                    <option value="playlist" disabled={playlists.length === 0}>
                      指定歌单
                    </option>
                  </select>

                  {syncScope === 'playlist' && playlists.length > 0 && (
                    <select
                      className="field-select"
                      value={activePlaylistIdForSync}
                      onChange={(e) => onChangeSyncPlaylist(e.target.value)}
                    >
                      {playlists.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.name} ({p.track_ids.length} 首)
                        </option>
                      ))}
                    </select>
                  )}

                  {activeDevice?.type === 'ipod_classic' && (
                    <>
                      <div style={{ fontWeight: 600, marginTop: 6 }}>iPod Classic 音频转码规格</div>
                      <select
                        className="field-select"
                        value={codec}
                        onChange={(e) => setCodec(e.target.value as 'alac' | 'aac')}
                      >
                        <option value="alac">16-bit / 44.1kHz ALAC（原厂无损）</option>
                        <option value="aac">AAC 256 kbps（更省容量）</option>
                      </select>
                    </>
                  )}
                </div>

                {activeDevice?.status === 'ready' && (
                  <div className="info-block">
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <strong>增量差异预览</strong>
                      <button type="button" className="icon-btn" onClick={runPreview} title="刷新差异">
                        <RefreshCw size={13} />
                      </button>
                    </div>
                    {previewing ? (
                      <div className="skeleton" style={{ height: 36 }} />
                    ) : preview ? (
                      <div className="mono" style={{ fontSize: 12, lineHeight: 1.7 }}>
                        新增：{preview.to_add_count} 首 · 跳过已有：{preview.skipped_count} 首
                        <br />
                        需实时转码：{preview.transcode_count} 首 · 预估占用 {formatBytes(preview.estimated_bytes)}
                        {!preview.fits && (
                          <div style={{ color: 'var(--state-err)', fontWeight: 700 }}>
                            设备剩余空间不足，请缩小歌单或改用 AAC 256k
                          </div>
                        )}
                      </div>
                    ) : (
                      <div style={{ color: 'var(--ink-secondary)' }}>点击刷新计算差异</div>
                    )}
                  </div>
                )}

                {syncProgress.running && (
                  <div className="info-block">
                    <div style={{ display: 'flex', justifyContent: 'space-between', fontWeight: 600 }}>
                      <span>正在同步 ({syncProgress.current}/{syncProgress.total})</span>
                      <span className="mono">{syncProgress.percent}%</span>
                    </div>
                    <div className="progress-track">
                      <div className="progress-fill" style={{ width: `${syncProgress.percent}%` }} />
                    </div>
                    <div style={{ color: 'var(--ink-secondary)', fontSize: 11 }}>
                      [{syncProgress.stage}] {syncProgress.title}
                    </div>
                  </div>
                )}

                {syncProgress.stage === 'done' && !syncProgress.running && (
                  <div className="tag-ok" style={{ padding: '8px 10px' }}>
                    <CheckCircle2 size={14} />
                    {activeDevice?.type === 'fiio_x5iii'
                      ? '同步完成，FLAC 曲目、歌词与播放列表已写入飞傲设备'
                      : '同步完成，iTunesDB Hash58 签写与回读校验均通过'}
                  </div>
                )}

                {syncProgress.error && (
                  <div className="tag-err" style={{ padding: '8px 10px' }}>
                    同步失败：{syncProgress.error}
                  </div>
                )}

                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={
                    !activeDevice ||
                    activeDevice.status !== 'ready' ||
                    syncProgress.running ||
                    targetTracks.length === 0 ||
                    (preview !== null && (!preview.fits || preview.to_add_count === 0))
                  }
                  onClick={handleStartSync}
                >
                  <UploadCloud size={15} />
                  {syncProgress.running
                    ? '同步执行中…'
                    : activeDevice?.type === 'ipod_classic'
                    ? '一键安全同步（自动备份 + Hash58）'
                    : '一键增量同步 FLAC + 歌词'}
                </button>

                <div style={{ fontSize: 11, color: 'var(--ink-muted)', display: 'flex', alignItems: 'center', gap: 5 }}>
                  <ShieldCheck size={13} />
                  每次写入 iPod 前均自动备份原 iTunesDB，可随时回滚。
                </div>

                {currentTrack && (
                  <div className="info-block" style={{ marginTop: 'auto' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <strong style={{ fontSize: 12 }}>当前载入母带</strong>
                      <span className="spec-badge">{currentTrack.spec_label}</span>
                    </div>
                    <div style={{ fontWeight: 600, fontSize: 13 }}>{currentTrack.title}</div>
                    <div style={{ color: 'var(--ink-secondary)' }}>
                      {currentTrack.artist} · {currentTrack.album}
                    </div>
                    <div className="mono" style={{ fontSize: 11, color: 'var(--ink-secondary)', wordBreak: 'break-all' }}>
                      {currentTrack.rel_path}
                    </div>
                  </div>
                )}
              </>
            )}
          </>
        ) : (
          <>
            {currentTrack ? (
              <>
                <div style={{ display: 'flex', gap: 12, alignItems: 'center' }}>
                  <CoverArt
                    trackId={currentTrack.id}
                    hasCover={currentTrack.has_cover}
                    label={currentTrack.album}
                    size={56}
                  />
                  <div style={{ minWidth: 0 }}>
                    <div style={{ fontWeight: 700, fontSize: 14 }}>{currentTrack.title}</div>
                    <div style={{ fontSize: 12, color: 'var(--ink-secondary)', marginTop: 2 }}>
                      {currentTrack.artist} · {currentTrack.album}
                    </div>
                    <div style={{ marginTop: 4 }}>
                      <span className="spec-badge">{currentTrack.spec_label}</span>
                    </div>
                  </div>
                </div>

                {lyrics.length === 0 ? (
                  <div className="empty-state" style={{ padding: '24px 8px' }}>
                    <div style={{ fontSize: 13 }}>当前曲目暂无 .lrc 时间轴歌词</div>
                  </div>
                ) : (
                  <div className="lyrics-list">
                    {lyrics.map((line, idx) => {
                      const active = idx === activeLyricIndex;
                      return (
                        <button
                          key={`${line.time}-${idx}`}
                          ref={active ? activeLyricRef : null}
                          type="button"
                          className={`lyric-line${active ? ' active' : ''}`}
                          onClick={() => onSeek(line.time)}
                        >
                          {line.text}
                        </button>
                      );
                    })}
                  </div>
                )}
              </>
            ) : (
              <div className="empty-state">
                <div style={{ fontWeight: 600, color: 'var(--ink-primary)' }}>尚未播放曲目</div>
                <div style={{ fontSize: 12 }}>在曲目表双击任意歌曲即可开始无损播放并联动滚动歌词。</div>
              </div>
            )}
          </>
        )}
      </div>
      </aside>
    </>
  );
};
