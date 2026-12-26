import React, { useEffect, useRef, useState } from 'react';
import {
  CheckCircle2,
  Copy,
  FolderOpen,
  Power,
  RefreshCw,
  Upload,
  X,
} from 'lucide-react';
import type { LanShareStatus } from '../types';
import { bridgeApi, serverApi } from '../api/client';

interface Props {
  open: boolean;
  bridgeOnline: boolean;
  onClose: () => void;
  onStatusChanged: (enabled: boolean) => void;
  onLibraryChanged: () => void;
  onNotify: (msg: string, isErr?: boolean) => void;
}

export const LanShareModal: React.FC<Props> = ({
  open,
  bridgeOnline,
  onClose,
  onStatusChanged,
  onLibraryChanged,
  onNotify,
}) => {
  const [status, setStatus] = useState<LanShareStatus | null>(null);
  const [busy, setBusy] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState('');
  const [dragOver, setDragOver] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const loadStatus = async () => {
    try {
      const s = await serverApi.shareStatus();
      setStatus(s);
      onStatusChanged(s.enabled);
    } catch (err: any) {
      onNotify(`读取共享状态失败：${err.message}`, true);
    }
  };

  useEffect(() => {
    if (open) {
      loadStatus();
    }
  }, [open]);

  if (!open) return null;

  const openNativeFolder = async (info: LanShareStatus) => {
    if (bridgeOnline) {
      try {
        const res = await bridgeApi.openShareFolder(info.webdav_url, info.windows_unc);
        onNotify(`已在资源管理器打开共享文件夹：${res.opened}`);
        return;
      } catch (err: any) {
        onNotify(`通过同步助手打开失败（${err.message}），可复制下方地址或下载快捷脚本打开`, true);
      }
    }
    // Fallback when bridge is offline: trigger .bat download for one-click Explorer open
    const a = document.createElement('a');
    a.href = serverApi.shareOpenScriptUrl();
    a.download = 'MusicAlive_OpenShare.bat';
    document.body.appendChild(a);
    a.click();
    a.remove();
    onNotify('已下载 MusicAlive_OpenShare.bat，双击即可直接在资源管理器打开共享文件夹');
  };

  const handleOneClickEnableAndOpen = async () => {
    setBusy(true);
    try {
      const next = await serverApi.shareToggle(true, false);
      setStatus(next);
      onStatusChanged(true);
      await openNativeFolder(next);
    } catch (err: any) {
      onNotify(`开启局域网共享失败：${err.message}`, true);
    } finally {
      setBusy(false);
    }
  };

  const handleToggleDisable = async () => {
    setBusy(true);
    try {
      const next = await serverApi.shareToggle(false);
      setStatus(next);
      onStatusChanged(false);
      onNotify('已关闭局域网共享文件夹');
    } catch (err: any) {
      onNotify(`关闭失败：${err.message}`, true);
    } finally {
      setBusy(false);
    }
  };

  const handleToggleReadOnly = async () => {
    if (!status) return;
    setBusy(true);
    try {
      const next = await serverApi.shareToggle(status.enabled, !status.read_only);
      setStatus(next);
      onNotify(next.read_only ? '已切换为只读共享模式' : '已切换为可读写模式（支持拷入音频）');
    } catch (err: any) {
      onNotify(`切换失败：${err.message}`, true);
    } finally {
      setBusy(false);
    }
  };

  const copyText = async (text: string, label: string) => {
    try {
      await navigator.clipboard.writeText(text);
      onNotify(`已复制 ${label}`);
    } catch {
      onNotify('浏览器剪贴板受限，请手动选中复制', true);
    }
  };

  const uploadFiles = async (fileList: FileList | File[]) => {
    const files = Array.from(fileList);
    if (files.length === 0) return;
    setUploading(true);
    let okCount = 0;
    try {
      for (let i = 0; i < files.length; i++) {
        const f = files[i];
        const rel = (f as any).webkitRelativePath || f.name;
        setUploadProgress(`正在上传 (${i + 1}/${files.length})：${rel}`);
        await serverApi.shareUploadFile(rel, f);
        okCount++;
      }
      onNotify(`已上传 ${okCount} 个文件到曲库目录，正在自动刷新索引…`);
      setTimeout(() => onLibraryChanged(), 2300);
    } catch (err: any) {
      onNotify(`上传中断（已成功 ${okCount} 个）：${err.message}`, true);
    } finally {
      setUploading(false);
      setUploadProgress('');
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" style={{ maxWidth: 560 }} onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <div>
            <div style={{ fontWeight: 700, fontSize: 16 }}>局域网共享文件夹</div>
            <div style={{ fontSize: 12, color: 'var(--ink-secondary)', marginTop: 2 }}>
              内置 WebDAV 共享，一键开启后即可直接打开文件夹拷入 / 拷出无损音频
            </div>
          </div>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="关闭">
            <X size={16} />
          </button>
        </div>

        <div className="modal-body" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          {!status?.enabled ? (
            <div className="info-block" style={{ gap: 12 }}>
              <div style={{ fontSize: 13, color: 'var(--ink-secondary)', lineHeight: 1.65 }}>
                点击下方按钮将立即开启本机局域网共享（复用当前端口，不与 NAS / Windows 的 445 端口冲突），并自动为您打开共享目录。拷入音频文件后曲库会自动刷新索引。
              </div>
              <button
                type="button"
                className="btn btn-primary"
                disabled={busy}
                onClick={handleOneClickEnableAndOpen}
                style={{ alignSelf: 'flex-start' }}
              >
                <FolderOpen size={15} />
                {busy ? '正在开启…' : '一键开启共享并打开文件夹'}
              </button>
            </div>
          ) : (
            <>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
                <span className="tag-ok">
                  <CheckCircle2 size={13} />
                  局域网共享运行中（{status.read_only ? '只读' : '可读写'}）
                </span>
                <div style={{ display: 'flex', gap: 8 }}>
                  <button type="button" className="btn btn-sm" disabled={busy} onClick={handleToggleReadOnly}>
                    {status.read_only ? '允许写入' : '切为只读'}
                  </button>
                  <button type="button" className="btn btn-sm btn-danger" disabled={busy} onClick={handleToggleDisable}>
                    <Power size={13} />
                    关闭共享
                  </button>
                </div>
              </div>

              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={() => openNativeFolder(status)}
                >
                  <FolderOpen size={15} />
                  {bridgeOnline ? '直接打开共享文件夹' : '下载快捷脚本打开文件夹 (.bat)'}
                </button>
                <button
                  type="button"
                  className="btn"
                  onClick={async () => {
                    await serverApi.rescan();
                    onLibraryChanged();
                    onNotify('曲库索引已刷新');
                  }}
                >
                  <RefreshCw size={14} />
                  刷新曲库索引
                </button>
              </div>

              <div className="info-block" style={{ gap: 8 }}>
                <div style={{ fontSize: 12, fontWeight: 600 }}>Windows 资源管理器地址（Win+R 或地址栏粘贴）</div>
                <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                  <code className="mono" style={{ flex: 1, fontSize: 12, wordBreak: 'break-all' }}>
                    {status.windows_unc}
                  </code>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => copyText(status.windows_unc, 'Windows 共享路径')}
                  >
                    <Copy size={13} />
                    复制
                  </button>
                </div>

                <div style={{ fontSize: 12, fontWeight: 600, marginTop: 4 }}>macOS Finder (⌘K) / 通用 WebDAV 地址</div>
                <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                  <code className="mono" style={{ flex: 1, fontSize: 12, wordBreak: 'break-all' }}>
                    {status.webdav_url}
                  </code>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => copyText(status.webdav_url, 'WebDAV 地址')}
                  >
                    <Copy size={13} />
                    复制
                  </button>
                </div>
              </div>

              {!status.read_only && (
                <div
                  onDragOver={(e) => {
                    e.preventDefault();
                    setDragOver(true);
                  }}
                  onDragLeave={() => setDragOver(false)}
                  onDrop={(e) => {
                    e.preventDefault();
                    setDragOver(false);
                    if (e.dataTransfer.files?.length) {
                      uploadFiles(e.dataTransfer.files);
                    }
                  }}
                  style={{
                    border: `1.5px dashed ${dragOver ? 'var(--accent)' : 'var(--border-strong)'}`,
                    background: dragOver ? 'var(--accent-soft)' : 'var(--bg-subtle)',
                    borderRadius: 8,
                    padding: '14px 16px',
                    textAlign: 'center',
                    display: 'flex',
                    flexDirection: 'column',
                    alignItems: 'center',
                    gap: 8,
                  }}
                >
                  <Upload size={18} color="var(--accent)" />
                  <div style={{ fontSize: 13, fontWeight: 600 }}>
                    {uploading ? uploadProgress : '也可以直接把 FLAC / WAV / MP3 音频拖到这里上传（不限单文件体积）'}
                  </div>
                  <input
                    ref={fileInputRef}
                    type="file"
                    multiple
                    accept=".flac,.alac,.wav,.mp3,.m4a,.ape,.ogg,.aac,.lrc,.jpg,.jpeg,.png"
                    style={{ display: 'none' }}
                    onChange={(e) => {
                      if (e.target.files?.length) {
                        uploadFiles(e.target.files);
                        e.target.value = '';
                      }
                    }}
                  />
                  <button
                    type="button"
                    className="btn btn-sm"
                    disabled={uploading}
                    onClick={() => fileInputRef.current?.click()}
                  >
                    选择本地音频文件上传
                  </button>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
};
