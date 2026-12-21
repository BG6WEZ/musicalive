import React, { useState } from 'react';
import { Check, Download, Image as ImageIcon, X } from 'lucide-react';
import { serverApi } from '../api/client';

export interface ExportRequest {
  title: string;
  trackIds: string[];
  archiveName: string;
}

interface Props {
  request: ExportRequest | null;
  onClose: () => void;
  onNotify: (msg: string, isErr?: boolean) => void;
}

const FORMAT_OPTIONS = [
  {
    id: 'original',
    name: '原格式无损',
    desc: '保留原始音频流不重编码（FLAC/MP3/M4A 自动内嵌 600×600 封面；WAV/APE 原样导出）',
  },
  {
    id: 'flac',
    name: 'FLAC 无损 (.flac)',
    desc: '标准 FLAC 封装 + Vorbis 标签 + 600×600 封面',
  },
  {
    id: 'alac',
    name: 'ALAC 无损 (.m4a)',
    desc: '16-bit / 44.1kHz Apple Lossless，兼容 iPod / macOS / iOS',
  },
  {
    id: 'mp3_320',
    name: 'MP3 320 kbps (.mp3)',
    desc: 'ID3v2.3 标准标签 + 600×600 封面，车载与全设备通用',
  },
  {
    id: 'aac_256',
    name: 'AAC 256 kbps (.m4a)',
    desc: '高音质小体积 + 600×600 封面',
  },
];

export const ExportModal: React.FC<Props> = ({ request, onClose, onNotify }) => {
  const [format, setFormat] = useState<string>('original');
  const [includeLrc, setIncludeLrc] = useState<boolean>(true);
  const [downloading, setDownloading] = useState<boolean>(false);

  if (!request) return null;

  const isBatch = request.trackIds.length > 1;

  const handleConfirm = async () => {
    setDownloading(true);
    try {
      const filename = await serverApi.exportDownload({
        track_ids: request.trackIds,
        format,
        archive_name: request.archiveName,
        include_lrc: includeLrc,
      });
      onNotify(`已开始下载：${filename}`);
      onClose();
    } catch (err: any) {
      onNotify(`本地导出失败：${err.message}`, true);
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="下载到本地"
      onClick={() => !downloading && onClose()}
    >
      <div className="modal-sheet" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <div>
            <div style={{ fontWeight: 700, fontSize: 15 }}>{request.title}</div>
            <div className="mono" style={{ fontSize: 11, color: 'var(--ink-secondary)', marginTop: 2 }}>
              共 {request.trackIds.length} 首 · {isBatch ? '打包为 ZIP 压缩包' : '直接下载单曲文件'}
            </div>
          </div>
          <button
            type="button"
            className="icon-btn"
            onClick={onClose}
            disabled={downloading}
            aria-label="关闭"
          >
            <X size={16} />
          </button>
        </div>

        <div className="modal-body">
          <div style={{ fontSize: 12, fontWeight: 600, color: 'var(--ink-secondary)' }}>
            选择导出音频格式
          </div>
          <div className="format-list">
            {FORMAT_OPTIONS.map((opt) => {
              const selected = format === opt.id;
              return (
                <button
                  key={opt.id}
                  type="button"
                  className={`format-option${selected ? ' selected' : ''}`}
                  onClick={() => setFormat(opt.id)}
                  disabled={downloading}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <span style={{ fontWeight: 600, fontSize: 13 }}>{opt.name}</span>
                    {selected && <Check size={15} color="var(--accent)" />}
                  </div>
                  <div style={{ fontSize: 12, color: 'var(--ink-secondary)', marginTop: 2 }}>
                    {opt.desc}
                  </div>
                </button>
              );
            })}
          </div>

          {isBatch && (
            <label
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 8,
                fontSize: 13,
                cursor: 'pointer',
                userSelect: 'none',
              }}
            >
              <input
                type="checkbox"
                checked={includeLrc}
                onChange={(e) => setIncludeLrc(e.target.checked)}
                disabled={downloading}
                style={{ accentColor: 'var(--accent)' }}
              />
              同时打包配套的 `.lrc` 同步歌词文件
            </label>
          )}

          <div className="info-block" style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
            <ImageIcon size={15} color="var(--accent)" style={{ flexShrink: 0 }} />
            <span style={{ color: 'var(--ink-secondary)', lineHeight: 1.5 }}>
              FLAC / MP3 / M4A 格式导出时自动写入标准歌名 / 歌手 / 专辑标签，并统一嵌入{' '}
              <strong className="mono" style={{ color: 'var(--ink-primary)' }}>600×600</strong>{' '}
              JPEG 专辑封面（WAV / APE 原格式导出保持母带原样）。
            </span>
          </div>
        </div>

        <div className="modal-footer">
          <button type="button" className="btn" onClick={onClose} disabled={downloading}>
            取消
          </button>
          <button type="button" className="btn btn-primary" onClick={handleConfirm} disabled={downloading}>
            <Download size={14} />
            {downloading ? '正在转码并嵌入 600×600 封面…' : isBatch ? '打包并下载到本地' : '下载到本地'}
          </button>
        </div>
      </div>
    </div>
  );
};
