import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  ChevronLeft,
  ChevronRight,
  Disc3,
  Download,
  ListMusic,
  Play,
  RotateCw,
  Volume2,
} from 'lucide-react';
import type { AlbumSummary, Track } from '../types';
import { formatDuration, serverApi } from '../api/client';

interface Props {
  albums: AlbumSummary[];
  allTracks: Track[];
  currentTrackId: string | null;
  isPlaying: boolean;
  onPlayTrack: (track: Track, list: Track[]) => void;
  onExportAlbum: (album: AlbumSummary) => void;
  onOpenAlbumDetail: (albumName: string) => void;
}

const VISIBLE_RADIUS = 8;

const JacketImage: React.FC<{ trackId: string; hasCover: boolean; alt: string }> = ({
  trackId,
  hasCover,
  alt,
}) => {
  const [failed, setFailed] = useState(false);
  if (!hasCover || failed) {
    return (
      <div className="cf-jacket-fallback">
        <Disc3 size={52} strokeWidth={1.3} />
        <span>{alt}</span>
      </div>
    );
  }
  return (
    <img
      src={serverApi.coverUrl(trackId)}
      alt={alt}
      draggable={false}
      onError={() => setFailed(true)}
    />
  );
};

export const CoverFlowView: React.FC<Props> = ({
  albums,
  allTracks,
  currentTrackId,
  onPlayTrack,
  onExportAlbum,
  onOpenAlbumDetail,
}) => {
  const [activeIdx, setActiveIdx] = useState(0);
  const [flipped, setFlipped] = useState(false);
  const wheelLockRef = useRef(0);
  const touchStartXRef = useRef<number | null>(null);

  const safeIdx = albums.length > 0 ? Math.min(activeIdx, albums.length - 1) : 0;
  const activeAlbum = albums[safeIdx] || null;

  const trackById = useMemo(() => {
    const map = new Map<string, Track>();
    allTracks.forEach((t) => map.set(t.id, t));
    return map;
  }, [allTracks]);

  const activeTracks = useMemo(() => {
    if (!activeAlbum) return [];
    return activeAlbum.track_ids
      .map((id) => trackById.get(id))
      .filter((t): t is Track => Boolean(t));
  }, [activeAlbum, trackById]);

  const goTo = useCallback(
    (next: number) => {
      if (albums.length === 0) return;
      const clamped = Math.max(0, Math.min(albums.length - 1, next));
      setActiveIdx(clamped);
      setFlipped(false);
    },
    [albums.length]
  );

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
      if (e.key === 'ArrowLeft') {
        e.preventDefault();
        goTo(safeIdx - 1);
      } else if (e.key === 'ArrowRight') {
        e.preventDefault();
        goTo(safeIdx + 1);
      } else if (e.key === 'Enter') {
        e.preventDefault();
        setFlipped((v) => !v);
      } else if (e.key === 'Escape' && flipped) {
        setFlipped(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [safeIdx, flipped, goTo]);

  const handleWheel = (e: React.WheelEvent) => {
    if (flipped) return;
    const delta = Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY;
    if (Math.abs(delta) < 10) return;
    const now = Date.now();
    if (now - wheelLockRef.current < 90) return;
    wheelLockRef.current = now;
    goTo(safeIdx + (delta > 0 ? 1 : -1));
  };

  const handleTouchStart = (e: React.TouchEvent) => {
    touchStartXRef.current = e.touches[0]?.clientX ?? null;
  };

  const handleTouchEnd = (e: React.TouchEvent) => {
    if (touchStartXRef.current === null) return;
    const endX = e.changedTouches[0]?.clientX ?? touchStartXRef.current;
    const dx = endX - touchStartXRef.current;
    touchStartXRef.current = null;
    if (Math.abs(dx) > 36) {
      goTo(safeIdx + (dx < 0 ? 1 : -1));
    }
  };

  if (albums.length === 0) {
    return (
      <div className="sheet">
        <div className="empty-state">当前曲库暂无专辑，采集无损音乐后即可体验 Cover Flow。</div>
      </div>
    );
  }

  const startIdx = Math.max(0, safeIdx - VISIBLE_RADIUS);
  const endIdx = Math.min(albums.length - 1, safeIdx + VISIBLE_RADIUS);
  const visibleSlice: Array<{ album: AlbumSummary; index: number }> = [];
  for (let i = startIdx; i <= endIdx; i++) {
    visibleSlice.push({ album: albums[i], index: i });
  }

  return (
    <>
      <div className="page-header">
        <div>
          <h1 className="page-title">Cover Flow</h1>
          <div className="page-meta" style={{ marginTop: 4 }}>
            <span className="tabular">
              第 {safeIdx + 1} / {albums.length} 张专辑
            </span>
            <span>滚轮 / 方向键切换 · 点击封套翻转查看曲目</span>
          </div>
        </div>
        {activeAlbum && (
          <div style={{ display: 'flex', gap: 8 }}>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => onExportAlbum(activeAlbum)}
            >
              <Download size={14} />
              下载此专辑
            </button>
            <button
              type="button"
              className="btn btn-sm btn-primary"
              onClick={() => {
                if (activeTracks.length > 0) {
                  onPlayTrack(activeTracks[0], activeTracks);
                }
              }}
            >
              <Play size={14} />
              播放整张专辑
            </button>
          </div>
        )}
      </div>

      <div
        className="sheet cf-shell"
        onWheel={handleWheel}
        onTouchStart={handleTouchStart}
        onTouchEnd={handleTouchEnd}
      >
        <div className="cf-stage">
          <button
            type="button"
            className="cf-nav-arrow left"
            aria-label="上一张专辑"
            disabled={safeIdx <= 0}
            onClick={() => goTo(safeIdx - 1)}
          >
            <ChevronLeft size={20} />
          </button>

          <div className="cf-viewport">
            <div className="cf-carousel">
              {visibleSlice.map(({ album, index }) => {
                const offset = index - safeIdx;
                const absOff = Math.abs(offset);
                const isCenter = offset === 0;

                const sign = offset < 0 ? -1 : 1;
                const translateX = isCenter ? 0 : sign * (178 + (absOff - 1) * 58);
                const translateZ = isCenter ? 110 : -40 - absOff * 22;
                const rotateY = isCenter ? 0 : -sign * 64;
                const scale = isCenter ? 1 : Math.max(0.76, 0.86 - (absOff - 1) * 0.02);
                const opacity = absOff > VISIBLE_RADIUS - 1 ? 0 : Math.max(0.32, 1 - absOff * 0.1);
                const zIndex = 100 - absOff;

                return (
                  <div
                    key={album.id}
                    className={`cf-item${isCenter ? ' is-center' : ''}`}
                    style={{
                      zIndex,
                      opacity,
                      transform: `translate3d(${translateX}px, 0, ${translateZ}px) rotateY(${rotateY}deg) scale(${scale})`,
                    }}
                    onClick={() => {
                      if (isCenter) {
                        setFlipped((v) => !v);
                      } else {
                        goTo(index);
                      }
                    }}
                  >
                    <div className={`cf-card-inner${isCenter && flipped ? ' is-flipped' : ''}`}>
                      <div className="cf-face cf-front">
                        <JacketImage
                          trackId={album.cover_track_id}
                          hasCover={album.has_cover}
                          alt={album.album}
                        />
                        {isCenter && (
                          <div className="cf-front-hint" aria-hidden="true">
                            <RotateCw size={11} />
                            点击翻转曲目
                          </div>
                        )}
                      </div>

                      {isCenter && (
                        <div
                          className="cf-face cf-back"
                          onClick={(e) => e.stopPropagation()}
                        >
                          <div className="cf-back-header">
                            <div className="cf-back-title" title={album.album}>{album.album}</div>
                            <div className="cf-back-artist" title={album.artist}>{album.artist}</div>
                            <button
                              type="button"
                              className="cf-back-flip-btn"
                              title="翻回封面"
                              onClick={() => setFlipped(false)}
                            >
                              <RotateCw size={12} />
                            </button>
                          </div>

                          <div className="cf-back-tracks">
                            {activeTracks.map((tr, tIdx) => {
                              const playingThis = tr.id === currentTrackId;
                              return (
                                <button
                                  key={tr.id}
                                  type="button"
                                  className={`cf-back-row${playingThis ? ' active' : ''}`}
                                  onClick={() => onPlayTrack(tr, activeTracks)}
                                >
                                  <span className="cf-back-num mono">
                                    {playingThis ? <Volume2 size={11} /> : tIdx + 1}
                                  </span>
                                  <span className="cf-back-name">{tr.title}</span>
                                  <span className="cf-back-dur mono">{formatDuration(tr.duration)}</span>
                                </button>
                              );
                            })}
                          </div>

                          <div className="cf-back-footer">
                            <button
                              type="button"
                              className="btn btn-sm"
                              style={{ flex: 1, height: 26, fontSize: 11 }}
                              onClick={() => onExportAlbum(album)}
                            >
                              <Download size={12} />
                              下载专辑
                            </button>
                            <button
                              type="button"
                              className="btn btn-sm"
                              style={{ flex: 1, height: 26, fontSize: 11 }}
                              onClick={() => onOpenAlbumDetail(album.album)}
                            >
                              <ListMusic size={12} />
                              列表视图
                            </button>
                          </div>
                        </div>
                      )}
                    </div>

                    <div
                      className={`cf-reflection${isCenter && flipped ? ' is-hidden' : ''}`}
                      aria-hidden="true"
                    >
                      <JacketImage
                        trackId={album.cover_track_id}
                        hasCover={album.has_cover}
                        alt=""
                      />
                      <div className="cf-reflection-mask" />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          <button
            type="button"
            className="cf-nav-arrow right"
            aria-label="下一张专辑"
            disabled={safeIdx >= albums.length - 1}
            onClick={() => goTo(safeIdx + 1)}
          >
            <ChevronRight size={20} />
          </button>

          {activeAlbum && (
            <div className="cf-caption-dock">
              <div className="cf-album-name" title={activeAlbum.album}>{activeAlbum.album}</div>
              <div className="cf-artist-name" title={activeAlbum.artist}>
                {activeAlbum.artist}
                <span className="cf-dot">·</span>
                <span className="mono">{activeAlbum.track_count} 首 · {activeAlbum.spec_label}</span>
              </div>

              <div className="cf-controls-row">
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => setFlipped((v) => !v)}
                >
                  <RotateCw size={12} />
                  {flipped ? '翻回封面' : '翻转曲目'}
                </button>

                <div className="cf-scrubber-wrap">
                  <input
                    type="range"
                    className="cf-scrubber"
                    min={0}
                    max={Math.max(0, albums.length - 1)}
                    value={safeIdx}
                    aria-label="Cover Flow 专辑滑块"
                    onChange={(e) => goTo(Number(e.target.value))}
                  />
                </div>

                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => onOpenAlbumDetail(activeAlbum.album)}
                >
                  <ListMusic size={12} />
                  查看曲目
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </>
  );
};
