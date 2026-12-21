import React from 'react';
import { Download } from 'lucide-react';
import type { ArtistSummary, GenreSummary } from '../types';
import { formatBytes } from '../api/client';
import { CoverArt } from './CoverArt';

interface Props {
  kind: 'artists' | 'genres';
  items: Array<ArtistSummary | GenreSummary>;
  loading: boolean;
  onSelect: (name: string) => void;
  onExportGroup: (name: string, trackIds: string[]) => void;
}

export const CatalogGroupView: React.FC<Props> = ({
  kind,
  items,
  loading,
  onSelect,
  onExportGroup,
}) => {
  const title = kind === 'artists' ? '歌手目录' : '风格分类';
  const unit = kind === 'artists' ? '位歌手' : '种风格';

  return (
    <>
      <div className="page-header">
        <h1 className="page-title">{title}</h1>
        <div className="page-meta tabular">共 {items.length} {unit}</div>
      </div>

      {loading ? (
        <div className="album-strip">
          {[1, 2, 3, 4, 5, 6, 7, 8].map((n) => (
            <div key={n} className="skeleton" style={{ height: 204 }} />
          ))}
        </div>
      ) : items.length === 0 ? (
        <div className="sheet">
          <div className="empty-state">当前曲库暂无数据</div>
        </div>
      ) : (
        <div className="album-strip">
          {items.map((item) => {
            const artistCount = 'artist_count' in item ? item.artist_count : null;
            return (
              <div
                key={item.id}
                className="album-card"
                role="button"
                tabIndex={0}
                onClick={() => onSelect(item.name)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    onSelect(item.name);
                  }
                }}
              >
                <CoverArt
                  trackId={item.cover_track_id}
                  hasCover={item.has_cover}
                  label={item.name}
                  size="full"
                />
                <div className="album-title" title={item.name}>{item.name}</div>
                <div className="album-sub">
                  {artistCount !== null
                    ? `${artistCount} 位歌手 · ${item.album_count} 张专辑`
                    : `${item.album_count} 张专辑`}
                </div>
                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: 6,
                    marginTop: 6,
                  }}
                >
                  <span className="album-spec mono" style={{ marginTop: 0 }}>
                    {item.track_count} 首 · {formatBytes(item.total_size_bytes)}
                  </span>
                  <button
                    type="button"
                    className="icon-btn"
                    title={`下载该${kind === 'artists' ? '歌手' : '风格'}全部曲目：${item.name}`}
                    aria-label={`下载 ${item.name}`}
                    onClick={(e) => {
                      e.stopPropagation();
                      onExportGroup(item.name, item.track_ids);
                    }}
                  >
                    <Download size={14} />
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </>
  );
};
