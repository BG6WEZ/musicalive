import React, { useState } from 'react';
import { Disc3 } from 'lucide-react';
import { serverApi } from '../api/client';

interface Props {
  trackId: string;
  hasCover: boolean;
  label: string;
  size?: number | 'full';
}

const ARCHIVAL_TONES = ['#283C52', '#3D483E', '#4F3C32', '#3B3D52', '#2E4A4B', '#544434'];

function pickTone(seed: string): string {
  let hash = 0;
  for (let i = 0; i < seed.length; i++) hash = (hash * 31 + seed.charCodeAt(i)) | 0;
  return ARCHIVAL_TONES[Math.abs(hash) % ARCHIVAL_TONES.length];
}

export const CoverArt: React.FC<Props> = ({ trackId, hasCover, label, size = 40 }) => {
  const [failed, setFailed] = useState(false);
  const isFull = size === 'full';
  const px = typeof size === 'number' ? size : 120;

  const boxStyle: React.CSSProperties = isFull
    ? {
        width: '100%',
        aspectRatio: '1 / 1',
        borderRadius: '4px',
        overflow: 'hidden',
        border: '1px solid var(--border-hairline)',
        background: '#E6E4DD',
        flexShrink: 0,
      }
    : {
        width: `${px}px`,
        height: `${px}px`,
        borderRadius: '4px',
        overflow: 'hidden',
        border: '1px solid var(--border-hairline)',
        background: '#E6E4DD',
        flexShrink: 0,
      };

  if (hasCover && !failed) {
    return (
      <div style={boxStyle}>
        <img
          src={serverApi.coverUrl(trackId)}
          alt={label}
          loading="lazy"
          onError={() => setFailed(true)}
          style={{
            width: '100%',
            height: '100%',
            objectFit: 'cover',
            display: 'block',
          }}
        />
      </div>
    );
  }

  return (
    <div
      aria-label={label}
      style={{
        ...boxStyle,
        border: 'none',
        background: pickTone(label || trackId),
        color: '#F3F2EE',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
      }}
    >
      <Disc3 size={!isFull && px < 48 ? 18 : 28} strokeWidth={1.6} />
    </div>
  );
};
