import React from 'react';
import {
  FileText,
  Pause,
  Play,
  Repeat,
  Repeat1,
  SkipBack,
  SkipForward,
  Volume2,
  VolumeX,
} from 'lucide-react';
import type { Track } from '../types';
import { formatDuration } from '../api/client';
import { CoverArt } from './CoverArt';

interface Props {
  track: Track | null;
  isPlaying: boolean;
  currentTime: number;
  duration: number;
  volume: number;
  loopOne: boolean;
  onTogglePlay: () => void;
  onPrev: () => void;
  onNext: () => void;
  onSeek: (sec: number) => void;
  onVolumeChange: (v: number) => void;
  onToggleLoop: () => void;
  onOpenLyrics: () => void;
}

export const PlayerBar: React.FC<Props> = ({
  track,
  isPlaying,
  currentTime,
  duration,
  volume,
  loopOne,
  onTogglePlay,
  onPrev,
  onNext,
  onSeek,
  onVolumeChange,
  onToggleLoop,
  onOpenLyrics,
}) => {
  const effectiveDuration = duration || track?.duration || 0;

  return (
    <footer className="player-bar">
      <div className="player-now">
        {track ? (
          <>
            <CoverArt
              trackId={track.id}
              hasCover={track.has_cover}
              label={track.album}
              size={46}
            />
            <div className="player-meta">
              <div className="player-title">{track.title}</div>
              <div className="player-artist">
                {track.artist} · <span className="mono">{track.spec_label}</span>
              </div>
            </div>
          </>
        ) : (
          <div className="player-meta">
            <div className="player-title" style={{ color: 'var(--ink-secondary)' }}>MusicAlive 无损播放器</div>
            <div className="player-artist">点击曲目列表开始播放，切页不中断</div>
          </div>
        )}
      </div>

      <div className="player-center">
        <div className="player-controls">
          <button type="button" className="icon-btn" onClick={onToggleLoop} title={loopOne ? '单曲循环' : '列表循环'}>
            {loopOne ? <Repeat1 size={16} color="var(--accent)" /> : <Repeat size={16} />}
          </button>
          <button type="button" className="icon-btn" onClick={onPrev} disabled={!track} title="上一首">
            <SkipBack size={18} />
          </button>
          <button
            type="button"
            className="play-circle"
            onClick={onTogglePlay}
            disabled={!track}
            aria-label={isPlaying ? '暂停' : '播放'}
          >
            {isPlaying ? <Pause size={17} /> : <Play size={17} style={{ marginLeft: 2 }} />}
          </button>
          <button type="button" className="icon-btn" onClick={onNext} disabled={!track} title="下一首">
            <SkipForward size={18} />
          </button>
          <button
            type="button"
            className="icon-btn mobile-lyrics-btn"
            style={{ display: 'none' }}
            onClick={onOpenLyrics}
            title="打开实时歌词"
            aria-label="打开实时歌词"
          >
            <FileText size={16} />
          </button>
        </div>
        <div className="seek-row">
          <span className="tabular">{formatDuration(currentTime)}</span>
          <input
            type="range"
            className="range-slider"
            min={0}
            max={Math.max(effectiveDuration, 1)}
            step={0.1}
            value={Math.min(currentTime, effectiveDuration || 1)}
            onChange={(e) => onSeek(Number(e.target.value))}
            disabled={!track}
            aria-label="播放进度"
          />
          <span className="tabular">{formatDuration(effectiveDuration)}</span>
        </div>
      </div>

      <div className="player-right">
        <button
          type="button"
          className="icon-btn"
          onClick={() => onVolumeChange(volume > 0 ? 0 : 0.85)}
          title={volume === 0 ? '取消静音' : '静音'}
        >
          {volume === 0 ? <VolumeX size={16} /> : <Volume2 size={16} />}
        </button>
        <input
          type="range"
          className="range-slider"
          style={{ maxWidth: 96 }}
          min={0}
          max={1}
          step={0.02}
          value={volume}
          onChange={(e) => onVolumeChange(Number(e.target.value))}
          aria-label="音量"
        />
        <button type="button" className="icon-btn" onClick={onOpenLyrics} title="打开实时歌词">
          <FileText size={16} />
        </button>
      </div>
    </footer>
  );
};
