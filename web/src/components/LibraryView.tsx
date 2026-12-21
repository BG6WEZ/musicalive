import React from 'react';
import {
  CheckSquare,
  Download,
  ListPlus,
  Pause,
  Play,
  RefreshCw,
  Square,
  Trash2,
  UploadCloud,
} from 'lucide-react';
import type { NavView, Track } from '../types';
import { formatBytes, formatDuration } from '../api/client';
import { CoverArt } from './CoverArt';

export interface LibraryFilter {
  type: 'album' | 'artist' | 'genre';
  value: string;
}

interface Props {
  tracks: Track[];
  loading: boolean;
  activeFilter: LibraryFilter | null;
  onClearFilter: () => void;
  onSwitchView: (v: NavView) => void;
  currentTrackId: string | null;
  isPlaying: boolean;
  onPlayTrack: (track: Track, list: Track[]) => void;
  selectedIds: Set<string>;
  onToggleSelect: (id: string) => void;
  onSelectAll: (ids: string[]) => void;
  onRescan: () => void;
  rescanning: boolean;
  onSyncSelected: () => void;
  onCreatePlaylistFromSelected: () => void;
  onExportTracks: (title: string, trackIds: string[], archiveName: string) => void;
  onDeleteTracks: (trackIds: string[], label: string) => void;
  searchQuery: string;
  musicPath: string;
}

const FILTER_PREFIX: Record<LibraryFilter['type'], string> = {
  album: '专辑',
  artist: '歌手',
  genre: '风格',
};

export const LibraryView: React.FC<Props> = ({
  tracks,
  loading,
  activeFilter,
  onClearFilter,
  onSwitchView,
  currentTrackId,
  isPlaying,
  onPlayTrack,
  selectedIds,
  onToggleSelect,
  onSelectAll,
  onRescan,
  rescanning,
  onSyncSelected,
  onCreatePlaylistFromSelected,
  onExportTracks,
  onDeleteTracks,
  searchQuery,
  musicPath,
}) => {
  const allSelected = tracks.length > 0 && tracks.every((t) => selectedIds.has(t.id));

  return (
    <>
      <div className="page-header">
        <div>
          <h1 className="page-title">
            {activeFilter
              ? `${FILTER_PREFIX[activeFilter.type]}：${activeFilter.value}`
              : '无损唱片与曲目'}
          </h1>
          <div className="page-meta" style={{ marginTop: 4 }}>
            <span className="mono">{musicPath}</span>
            <span className="tabular">共 {tracks.length} 首</span>
            {activeFilter ? (
              <button type="button" className="btn btn-sm" onClick={onClearFilter}>
                返回全部曲目
              </button>
            ) : (
              <div className="inline-browse-tabs" role="tablist" aria-label="曲库分类视图">
                <button type="button" className="browse-chip active" onClick={() => onSwitchView('library')}>
                  全部曲目
                </button>
                <button type="button" className="browse-chip" onClick={() => onSwitchView('artists')}>
                  按歌手
                </button>
                <button type="button" className="browse-chip" onClick={() => onSwitchView('albums')}>
                  按专辑
                </button>
                <button type="button" className="browse-chip" onClick={() => onSwitchView('genres')}>
                  按风格
                </button>
                <button type="button" className="browse-chip" onClick={() => onSwitchView('coverflow')}>
                  Cover Flow
                </button>
              </div>
            )}
          </div>
        </div>

        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          {activeFilter && tracks.length > 0 && (
            <button
              type="button"
              className="btn btn-sm btn-primary"
              onClick={() =>
                onExportTracks(
                  `下载${FILTER_PREFIX[activeFilter.type]}：${activeFilter.value}`,
                  tracks.map((t) => t.id),
                  activeFilter.value
                )
              }
            >
              <Download size={14} strokeWidth={1.8} />
              下载全部 ({tracks.length})
            </button>
          )}
          {selectedIds.size > 0 && (
            <>
              <button
                type="button"
                className="btn btn-sm"
                onClick={() =>
                  onExportTracks(
                    `批量下载已选 ${selectedIds.size} 首`,
                    Array.from(selectedIds),
                    `MusicAlive_精选_${selectedIds.size}首`
                  )
                }
              >
                <Download size={14} strokeWidth={1.8} />
                下载到本地 ({selectedIds.size})
              </button>
              <button type="button" className="btn btn-sm" onClick={onCreatePlaylistFromSelected}>
                <ListPlus size={14} strokeWidth={1.8} />
                存为歌单 ({selectedIds.size})
              </button>
              <button type="button" className="btn btn-sm btn-primary" onClick={onSyncSelected}>
                <UploadCloud size={14} strokeWidth={1.8} />
                同步已选 ({selectedIds.size})
              </button>
              <button
                type="button"
                className="btn btn-sm btn-danger"
                onClick={() =>
                  onDeleteTracks(Array.from(selectedIds), `选中的 ${selectedIds.size} 首曲目`)
                }
              >
                <Trash2 size={14} strokeWidth={1.8} />
                删除已选 ({selectedIds.size})
              </button>
            </>
          )}
          <button type="button" className="btn btn-sm" onClick={onRescan} disabled={rescanning}>
            <RefreshCw size={14} strokeWidth={1.8} />
            {rescanning ? '扫描中…' : '重新扫描曲库'}
          </button>
        </div>
      </div>

      <div className="sheet sheet-scroll-fill">
        {loading ? (
          <div style={{ padding: 16, display: 'flex', flexDirection: 'column', gap: 10 }}>
            {[1, 2, 3, 4, 5, 6].map((n) => (
              <div key={n} className="skeleton" style={{ height: 34, width: '100%' }} />
            ))}
          </div>
        ) : tracks.length === 0 ? (
          <div className="empty-state">
            <div style={{ fontWeight: 600, color: 'var(--ink-primary)' }}>
              {searchQuery ? `未在本地曲库中找到「${searchQuery}」` : '当前曲库为空'}
            </div>
            <div style={{ fontSize: 12 }}>
              可在顶部输入歌名点击「全网搜歌」，或直接粘贴 QQ 音乐 / 网易云歌单链接抓取无损曲目。
            </div>
          </div>
        ) : (
          <table className="data-table">
            <thead>
              <tr>
                <th style={{ width: 34 }}>
                  <button
                    type="button"
                    className="icon-btn"
                    title={allSelected ? '取消全选' : '全选当前列表'}
                    onClick={() => onSelectAll(allSelected ? [] : tracks.map((t) => t.id))}
                  >
                    {allSelected ? <CheckSquare size={15} /> : <Square size={15} />}
                  </button>
                </th>
                <th style={{ width: 34 }}>#</th>
                <th style={{ width: '30%' }}>曲目</th>
                <th className="col-hide-sm">歌手 / 专辑</th>
                <th style={{ width: 112 }}>音频规格</th>
                <th className="col-hide-sm" style={{ width: 46 }}>歌词</th>
                <th className="col-hide-sm" style={{ width: 72 }}>体积</th>
                <th style={{ width: 54, textAlign: 'right' }}>时长</th>
                <th style={{ width: 68, textAlign: 'right' }}>操作</th>
              </tr>
            </thead>
            <tbody>
              {tracks.map((track, idx) => {
                const active = track.id === currentTrackId;
                const checked = selectedIds.has(track.id);
                const isHiRes = track.bits_per_sample > 16 || track.sample_rate > 48000;
                return (
                  <tr
                    key={track.id}
                    className={active ? 'is-playing' : undefined}
                    onDoubleClick={() => onPlayTrack(track, tracks)}
                  >
                    <td>
                      <button
                        type="button"
                        className="icon-btn"
                        aria-label={`选择 ${track.title}`}
                        onClick={() => onToggleSelect(track.id)}
                      >
                        {checked ? (
                          <CheckSquare size={15} color="var(--accent)" />
                        ) : (
                          <Square size={15} />
                        )}
                      </button>
                    </td>
                    <td>
                      <button
                        type="button"
                        className="icon-btn"
                        title={active && isPlaying ? '暂停' : '播放'}
                        onClick={() => onPlayTrack(track, tracks)}
                      >
                        {active && isPlaying ? (
                          <Pause size={14} color="var(--accent)" />
                        ) : active ? (
                          <Play size={14} color="var(--accent)" />
                        ) : (
                          <span className="mono" style={{ fontSize: 11, color: 'var(--ink-muted)' }}>
                            {String(idx + 1).padStart(2, '0')}
                          </span>
                        )}
                      </button>
                    </td>
                    <td>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 10, minWidth: 0 }}>
                        <CoverArt
                          trackId={track.id}
                          hasCover={track.has_cover}
                          label={track.album}
                          size={34}
                        />
                        <div style={{ minWidth: 0 }}>
                          <div className="track-title" style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                            {track.title}
                          </div>
                        </div>
                      </div>
                    </td>
                    <td className="col-hide-sm">
                      <div style={{ fontSize: 13, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{track.artist}</div>
                      <div className="track-sub" style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                        {track.album}
                        {track.genre && track.genre !== '未分类' ? ` · ${track.genre}` : ''}
                      </div>
                    </td>
                    <td>
                      <span className={`spec-badge${isHiRes ? ' hires' : ''}`}>
                        {track.spec_label}
                      </span>
                    </td>
                    <td className="col-hide-sm">
                      {track.has_lrc ? (
                        <span className="mono" style={{ fontSize: 11, color: 'var(--state-ok)' }}>LRC</span>
                      ) : (
                        <span className="mono" style={{ fontSize: 11, color: 'var(--ink-muted)' }}>—</span>
                      )}
                    </td>
                    <td className="mono col-hide-sm" style={{ fontSize: 12, color: 'var(--ink-secondary)' }}>
                      {formatBytes(track.size_bytes)}
                    </td>
                    <td className="mono" style={{ fontSize: 12, textAlign: 'right', color: 'var(--ink-secondary)' }}>
                      {formatDuration(track.duration)}
                    </td>
                    <td style={{ textAlign: 'right', whiteSpace: 'nowrap' }}>
                      <button
                        type="button"
                        className="icon-btn"
                        title={`下载到本地：${track.title}`}
                        aria-label={`下载 ${track.title}`}
                        onClick={() =>
                          onExportTracks(
                            `下载单曲：${track.title}`,
                            [track.id],
                            `${track.title} - ${track.artist}`
                          )
                        }
                      >
                        <Download size={14} />
                      </button>
                      <button
                        type="button"
                        className="icon-btn icon-btn-danger"
                        title={`删除歌曲：${track.title}`}
                        aria-label={`删除 ${track.title}`}
                        onClick={() =>
                          onDeleteTracks([track.id], `《${track.title}》`)
                        }
                      >
                        <Trash2 size={14} />
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>
    </>
  );
};
