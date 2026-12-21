import React from 'react';
import { Download } from 'lucide-react';
import type { AlbumSummary } from '../types';
import { formatBytes } from '../api/client';
import { CoverArt } from './CoverArt';

interface Props {
  albums: AlbumSummary[];
  loading: boolean;
  onSelectAlbum: (album: string) => void;
  onExportAlbum: (album: AlbumSummary) => void;
}

export const AlbumsView: React.FC<Props> = ({ albums, loading, onSelectAlbum, onExportAlbum }) => {
  return (
    <>
      <div className="page-header">
        <h1 className="page-title">专辑封套目录</h1>
        <div className="page-meta tabular">共 {albums.length} 张专辑</div>
      </div>

      {loading ? (
        <div className="album-strip">
          {[1, 2, 3, 4, 5, 6, 7, 8].map((n) => (
            <div key={n} className="skeleton" style={{ height: 204 }} />
          ))}
        </div>
      ) : (
        <div className="album-strip">
          {albums.map((alb) => (
            <div
              key={alb.id}
              className="album-card"
              role="button"
              tabIndex={0}
              onClick={() => onSelectAlbum(alb.album)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault();
                  onSelectAlbum(alb.album);
                }
              }}
            >
              <CoverArt
                trackId={alb.cover_track_id}
                hasCover={alb.has_cover}
                label={alb.album}
                size="full"
              />
              <div className="album-title" title={alb.album}>{alb.album}</div>
              <div className="album-sub" title={alb.artist}>{alb.artist}</div>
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
                  {alb.track_count} 首 · {formatBytes(alb.total_size_bytes)}
                </span>
                <button
                  type="button"
                  className="icon-btn"
                  title={`下载整张专辑：${alb.album}`}
                  aria-label={`下载专辑 ${alb.album}`}
                  onClick={(e) => {
                    e.stopPropagation();
                    onExportAlbum(alb);
                  }}
                >
                  <Download size={14} />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </>
  );
};
