import React, { useState } from 'react';
import { Download, Pencil, Play, Plus, Trash2, UploadCloud, X } from 'lucide-react';
import type { Playlist, Track } from '../types';
import { formatDuration } from '../api/client';

interface Props {
  playlists: Playlist[];
  allTracks: Track[];
  onCreatePlaylist: (name: string, trackIds: string[], description: string) => Promise<void>;
  onUpdatePlaylist: (id: string, patch: Partial<Pick<Playlist, 'name' | 'description' | 'track_ids'>>) => Promise<void>;
  onDeletePlaylist: (id: string) => Promise<void>;
  onPlayTrack: (track: Track, list: Track[]) => void;
  onSyncPlaylist: (playlist: Playlist) => void;
  onExportPlaylist: (playlist: Playlist) => void;
}

export const PlaylistsView: React.FC<Props> = ({
  playlists,
  allTracks,
  onCreatePlaylist,
  onUpdatePlaylist,
  onDeletePlaylist,
  onPlayTrack,
  onSyncPlaylist,
  onExportPlaylist,
}) => {
  const [name, setName] = useState('');
  const [desc, setDesc] = useState('');
  const [seedRecent, setSeedRecent] = useState(false);
  const [addTrackId, setAddTrackId] = useState('');
  const [selectedPlaylistId, setSelectedPlaylistId] = useState<string | null>(
    playlists[0]?.id ?? null
  );
  const [creating, setCreating] = useState(false);

  const trackMap = new Map(allTracks.map((t) => [t.id, t]));
  const activePl = playlists.find((p) => p.id === selectedPlaylistId) || playlists[0] || null;
  const activeTracks = (activePl?.track_ids || [])
    .map((id) => trackMap.get(id))
    .filter((t): t is Track => Boolean(t));

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    setCreating(true);
    try {
      const initialIds = seedRecent ? allTracks.slice(0, 20).map((t) => t.id) : [];
      await onCreatePlaylist(name.trim(), initialIds, desc.trim());
      setName('');
      setDesc('');
    } finally {
      setCreating(false);
    }
  };

  return (
    <>
      <div className="page-header">
        <h1 className="page-title">歌单管理与同步集合</h1>
        <div className="page-meta">歌单自动持久化保存在服务端数据目录，可直接作为 iPod / 飞傲同步源</div>
      </div>

      <form
        onSubmit={handleCreate}
        className="sheet"
        style={{ padding: 14, display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}
      >
        <input
          className="field-input"
          style={{ flex: 1, minWidth: 180 }}
          placeholder="新建歌单名称（例如：车载粤语精选 / iPod 随身听）"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <input
          className="field-input"
          style={{ flex: 1, minWidth: 180 }}
          placeholder="备注说明（可选）"
          value={desc}
          onChange={(e) => setDesc(e.target.value)}
        />
        <label style={{ display: 'inline-flex', alignItems: 'center', gap: 5, fontSize: 12, color: 'var(--ink-secondary)', cursor: 'pointer' }}>
          <input
            type="checkbox"
            checked={seedRecent}
            onChange={(e) => setSeedRecent(e.target.checked)}
          />
          附带最近 20 首
        </label>
        <button type="submit" className="btn btn-primary" disabled={creating || !name.trim()}>
          <Plus size={15} />
          新建歌单
        </button>
      </form>

      {playlists.length === 0 ? (
        <div className="sheet empty-state">
          <div style={{ fontWeight: 600, color: 'var(--ink-primary)' }}>还没有自建歌单</div>
          <div style={{ fontSize: 12 }}>
            可以在上方创建歌单，或者在「唱片与曲目」页面勾选歌曲后点击「存为歌单」。
          </div>
        </div>
      ) : (
        <div style={{ display: 'grid', gridTemplateColumns: '260px minmax(0, 1fr)', gap: 16 }}>
          <div className="sheet" style={{ display: 'flex', flexDirection: 'column' }}>
            {playlists.map((pl) => {
              const on = activePl?.id === pl.id;
              return (
                <div
                  key={pl.id}
                  onClick={() => setSelectedPlaylistId(pl.id)}
                  style={{
                    padding: '12px 14px',
                    borderBottom: '1px solid var(--border-hairline)',
                    background: on ? 'var(--accent-soft)' : 'transparent',
                    cursor: 'pointer',
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    gap: 8,
                  }}
                >
                  <div style={{ minWidth: 0 }}>
                    <div style={{ fontWeight: 600, color: on ? 'var(--accent)' : 'var(--ink-primary)' }}>
                      {pl.name}
                    </div>
                    <div className="mono" style={{ fontSize: 11, color: 'var(--ink-secondary)', marginTop: 2 }}>
                      {pl.track_ids.length} 首
                    </div>
                  </div>
                  <button
                    type="button"
                    className="icon-btn"
                    title="删除歌单"
                    onClick={(e) => {
                      e.stopPropagation();
                      if (window.confirm(`确定要删除歌单「${pl.name}」吗？（不会删除曲库中的音频文件）`)) {
                        onDeletePlaylist(pl.id);
                      }
                    }}
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
              );
            })}
          </div>

          {activePl && (
            <div className="sheet">
              <div
                style={{
                  padding: '12px 16px',
                  borderBottom: '1px solid var(--border-hairline)',
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  gap: 12,
                }}
              >
                <div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                    <div style={{ fontWeight: 700, fontSize: 15 }}>{activePl.name}</div>
                    <button
                      type="button"
                      className="icon-btn"
                      title="重命名歌单"
                      onClick={() => {
                        const nextName = window.prompt('请输入新的歌单名称：', activePl.name);
                        if (nextName && nextName.trim() && nextName.trim() !== activePl.name) {
                          onUpdatePlaylist(activePl.id, { name: nextName.trim() });
                        }
                      }}
                    >
                      <Pencil size={13} />
                    </button>
                  </div>
                  {activePl.description && (
                    <div style={{ fontSize: 12, color: 'var(--ink-secondary)', marginTop: 2 }}>
                      {activePl.description}
                    </div>
                  )}
                </div>
                <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
                  {allTracks.length > activeTracks.length && (
                    <select
                      className="field-select"
                      style={{ maxWidth: 200 }}
                      value={addTrackId}
                      onChange={(e) => {
                        const tid = e.target.value;
                        setAddTrackId('');
                        if (tid && !activePl.track_ids.includes(tid)) {
                          onUpdatePlaylist(activePl.id, {
                            track_ids: [...activePl.track_ids, tid],
                          });
                        }
                      }}
                    >
                      <option value="">+ 添加曲目到歌单…</option>
                      {allTracks
                        .filter((t) => !activePl.track_ids.includes(t.id))
                        .slice(0, 120)
                        .map((t) => (
                          <option key={t.id} value={t.id}>
                            {t.title} — {t.artist}
                          </option>
                        ))}
                    </select>
                  )}
                  {activeTracks.length > 0 && (
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => onPlayTrack(activeTracks[0], activeTracks)}
                    >
                      <Play size={13} />
                      播放全部
                    </button>
                  )}
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => onExportPlaylist(activePl)}
                  >
                    <Download size={14} />
                    下载到本地
                  </button>
                  <button
                    type="button"
                    className="btn btn-sm btn-primary"
                    onClick={() => onSyncPlaylist(activePl)}
                  >
                    <UploadCloud size={14} />
                    同步此歌单到设备
                  </button>
                </div>
              </div>

              <table className="data-table">
                <thead>
                  <tr>
                    <th style={{ width: 42 }}>#</th>
                    <th>曲目</th>
                    <th>歌手</th>
                    <th style={{ width: 100 }}>规格</th>
                    <th style={{ width: 68, textAlign: 'right' }}>时长</th>
                    <th style={{ width: 44, textAlign: 'right' }} />
                  </tr>
                </thead>
                <tbody>
                  {activeTracks.length === 0 ? (
                    <tr>
                      <td colSpan={6} style={{ textAlign: 'center', color: 'var(--ink-muted)', padding: '24px 12px' }}>
                        当前歌单暂无曲目，可在「唱片与曲目」中勾选曲目创建或添加。
                      </td>
                    </tr>
                  ) : (
                    activeTracks.map((t, i) => (
                      <tr key={t.id} onDoubleClick={() => onPlayTrack(t, activeTracks)}>
                        <td className="mono" style={{ fontSize: 11, color: 'var(--ink-muted)' }}>
                          {String(i + 1).padStart(2, '0')}
                        </td>
                        <td className="track-title">{t.title}</td>
                        <td>{t.artist}</td>
                        <td><span className="spec-badge">{t.spec_label}</span></td>
                        <td className="mono" style={{ textAlign: 'right', fontSize: 12 }}>
                          {formatDuration(t.duration)}
                        </td>
                        <td style={{ textAlign: 'right' }}>
                          <button
                            type="button"
                            className="icon-btn"
                            title="从歌单移出"
                            onClick={() =>
                              onUpdatePlaylist(activePl.id, {
                                track_ids: activePl.track_ids.filter((id) => id !== t.id),
                              })
                            }
                          >
                            <X size={13} />
                          </button>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </>
  );
};
