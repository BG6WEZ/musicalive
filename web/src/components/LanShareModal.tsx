import React, { useEffect, useRef, useState } from 'react';
import {
  CheckCircle2,
  Copy,
  FolderOpen,
  Lock,
  Power,
  Radio,
  RefreshCw,
  Unlock,
  UploadCloud,
  X,
} from 'lucide-react';
import type { DlnaStatus, LanShareStatus } from '../types';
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
  const [tab, setTab] = useState<'share' | 'stream'>('share');
  const [status, setStatus] = useState<LanShareStatus | null>(null);
  const [dlna, setDlna] = useState<DlnaStatus | null>(null);
  const [busy, setBusy] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState('');
  const [dragOver, setDragOver] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const loadStatus = async () => {
    try {
      const [s, d] = await Promise.all([serverApi.shareStatus(), serverApi.dlnaStatus()]);
      setStatus(s);
      setDlna(d);
      onStatusChanged(s.enabled);
    } catch (err: any) {
      onNotify(`读取共享与串流状态失败：${err.message}`, true);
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

  const handleToggleDlna = async () => {
    if (!dlna) return;
    setBusy(true);
    try {
      const next = await serverApi.dlnaToggle(!dlna.enabled);
      setDlna(next);
      onNotify(next.enabled ? `已开启 DLNA 串流服务（${next.friendly_name}）` : '已关闭 DLNA 串流服务');
    } catch (err: any) {
      onNotify(`切换 DLNA 失败：${err.message}`, true);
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
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="局域网共享文件夹"
      onClick={onClose}
    >
      <div
        className="modal-sheet"
        style={{ maxWidth: 540 }}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="modal-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <div
              style={{
                width: 34,
                height: 34,
                borderRadius: 8,
                background: 'var(--accent-soft)',
                color: 'var(--accent)',
                display: 'inline-flex',
                alignItems: 'center',
                justifyContent: 'center',
                flexShrink: 0,
              }}
            >
              <FolderOpen size={17} strokeWidth={2} />
            </div>
            <div>
              <div style={{ fontWeight: 700, fontSize: 15, color: 'var(--ink-primary)' }}>
                局域网共享与无损串流
              </div>
              <div style={{ fontSize: 12, color: 'var(--ink-secondary)', marginTop: 2 }}>
                WebDAV 文件夹拷贝 · DLNA / OpenSubsonic 手机与网播串流
              </div>
            </div>
          </div>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="关闭">
            <X size={16} />
          </button>
        </div>

        <div className="modal-body" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          {/* Mode Switcher */}
          <div className="inline-browse-tabs" role="tablist" style={{ alignSelf: 'flex-start' }}>
            <button
              type="button"
              className={`browse-chip${tab === 'share' ? ' active' : ''}`}
              onClick={() => setTab('share')}
            >
              <FolderOpen size={12} style={{ marginRight: 4, verticalAlign: '-2px' }} />
              共享文件夹 (WebDAV)
            </button>
            <button
              type="button"
              className={`browse-chip${tab === 'stream' ? ' active' : ''}`}
              onClick={() => setTab('stream')}
            >
              <Radio size={12} style={{ marginRight: 4, verticalAlign: '-2px' }} />
              无损串流 (DLNA / 飞傲)
            </button>
          </div>

          {tab === 'stream' ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              {/* DLNA / UPnP MediaServer */}
              <div
                style={{
                  background: 'var(--bg-subtle)',
                  border: '1px solid var(--border-hairline)',
                  borderRadius: 8,
                  padding: '12px 14px',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 10,
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <Radio size={15} color="var(--accent)" />
                    <strong style={{ fontSize: 13 }}>DLNA / UPnP 媒体服务器</strong>
                    <span className={dlna?.enabled ? 'tag-ok' : 'spec-badge'}>
                      {dlna?.enabled ? (dlna.ssdp_active ? '局域网广播中' : '已开启') : '已关闭'}
                    </span>
                  </div>
                  <button
                    type="button"
                    className={`btn btn-sm${dlna?.enabled ? '' : ' btn-primary'}`}
                    disabled={busy}
                    onClick={handleToggleDlna}
                  >
                    {dlna?.enabled ? '关闭 DLNA' : '开启 DLNA'}
                  </button>
                </div>
                <div style={{ fontSize: 12, color: 'var(--ink-secondary)', lineHeight: 1.6 }}>
                  开启后，同一 Wi-Fi 下的 <strong>飞傲音乐 / 海贝音乐 / BubbleUPnP / 网播 / 功放</strong> 可在「多媒体服务 / DLNA」中自动发现 <code className="mono">{dlna?.friendly_name || 'MusicAlive'}</code>，免填账号密码直接无损串流播放。
                </div>
                {dlna?.device_url && (
                  <div
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: 8,
                      background: 'var(--bg-surface)',
                      border: '1px solid var(--border-hairline)',
                      borderRadius: 6,
                      padding: '6px 8px 6px 10px',
                    }}
                  >
                    <code className="mono" style={{ flex: 1, fontSize: 11, color: 'var(--ink-secondary)', wordBreak: 'break-all' }}>
                      {dlna.device_url}
                    </code>
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => copyText(dlna.device_url, 'DLNA 描述地址')}
                    >
                      <Copy size={12} />
                      复制
                    </button>
                  </div>
                )}
              </div>

              {/* FiiO Music WebDAV & OpenSubsonic quick guide */}
              <div
                style={{
                  background: 'var(--bg-subtle)',
                  border: '1px solid var(--border-hairline)',
                  borderRadius: 8,
                  padding: '12px 14px',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 10,
                }}
              >
                <div style={{ fontSize: 12, fontWeight: 700, color: 'var(--ink-primary)' }}>
                  飞傲音乐「添加 → WebDAV」串流参数
                </div>
                <div style={{ fontSize: 12, color: 'var(--ink-secondary)', lineHeight: 1.6 }}>
                  若需在飞傲音乐手动添加 WebDAV（请确保已开启共享文件夹）：地址填下方 URL，账号/密码可任填（如 <code className="mono">admin / musicalive</code>）。
                </div>
                {status?.webdav_url && (
                  <div
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: 8,
                      background: 'var(--bg-surface)',
                      border: '1px solid var(--border-hairline)',
                      borderRadius: 6,
                      padding: '6px 8px 6px 10px',
                    }}
                  >
                    <code className="mono" style={{ flex: 1, fontSize: 12, wordBreak: 'break-all' }}>
                      {status.webdav_url}
                    </code>
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => copyText(status.webdav_url, 'WebDAV 地址')}
                    >
                      <Copy size={12} />
                      复制
                    </button>
                  </div>
                )}

                <div style={{ fontSize: 12, fontWeight: 700, color: 'var(--ink-primary)', marginTop: 4 }}>
                  手机端 OpenSubsonic 串流（音流 / Symfonium / Amperfy）
                </div>
                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 8,
                    background: 'var(--bg-surface)',
                    border: '1px solid var(--border-hairline)',
                    borderRadius: 6,
                    padding: '6px 8px 6px 10px',
                  }}
                >
                  <code className="mono" style={{ flex: 1, fontSize: 12, wordBreak: 'break-all' }}>
                    {window.location.origin}
                  </code>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => copyText(window.location.origin, 'OpenSubsonic 服务器地址')}
                  >
                    <Copy size={12} />
                    复制
                  </button>
                </div>
              </div>
            </div>
          ) : !status?.enabled ? (
            <div
              style={{
                background: 'var(--bg-subtle)',
                border: '1px solid var(--border-hairline)',
                borderRadius: 8,
                padding: '18px 16px',
                display: 'flex',
                flexDirection: 'column',
                gap: 14,
              }}
            >
              <div style={{ fontSize: 13, color: 'var(--ink-secondary)', lineHeight: 1.7 }}>
                开启后可直接用 Windows 资源管理器或 macOS Finder 打开曲库目录自由拷贝无损音频，无需配置 Samba 或 SSH；拷入完成后曲库会自动重新索引。
              </div>
              <button
                type="button"
                className="btn btn-primary"
                disabled={busy}
                onClick={handleOneClickEnableAndOpen}
                style={{ alignSelf: 'flex-start', padding: '8px 16px' }}
              >
                <FolderOpen size={15} />
                {busy ? '正在开启…' : '一键开启共享并打开文件夹'}
              </button>
            </div>
          ) : (
            <>
              {/* Status Strip */}
              <div
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  gap: 10,
                  flexWrap: 'wrap',
                  padding: '10px 12px',
                  background: 'var(--bg-subtle)',
                  border: '1px solid var(--border-hairline)',
                  borderRadius: 8,
                }}
              >
                <span className="tag-ok">
                  <CheckCircle2 size={13} />
                  共享运行中 · {status.read_only ? '只读' : '可读写'}
                </span>
                <div style={{ display: 'flex', gap: 6 }}>
                  <button type="button" className="btn btn-sm" disabled={busy} onClick={handleToggleReadOnly}>
                    {status.read_only ? <Unlock size={12} /> : <Lock size={12} />}
                    {status.read_only ? '允许写入' : '切为只读'}
                  </button>
                  <button type="button" className="btn btn-sm btn-danger" disabled={busy} onClick={handleToggleDisable}>
                    <Power size={12} />
                    关闭共享
                  </button>
                </div>
              </div>

              {/* Primary Actions */}
              <div style={{ display: 'grid', gridTemplateColumns: '1fr auto', gap: 8 }}>
                <button
                  type="button"
                  className="btn btn-primary"
                  style={{ justifyContent: 'center' }}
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
                  刷新曲库
                </button>
              </div>

              {/* Address Card */}
              <div
                style={{
                  background: 'var(--bg-subtle)',
                  border: '1px solid var(--border-hairline)',
                  borderRadius: 8,
                  padding: '12px 14px',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 10,
                }}
              >
                <div>
                  <div style={{ fontSize: 11, fontWeight: 600, color: 'var(--ink-secondary)', marginBottom: 5 }}>
                    Windows 资源管理器地址（Win+R 或地址栏粘贴）
                  </div>
                  <div
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: 8,
                      background: 'var(--bg-surface)',
                      border: '1px solid var(--border-hairline)',
                      borderRadius: 6,
                      padding: '6px 8px 6px 10px',
                    }}
                  >
                    <code className="mono" style={{ flex: 1, fontSize: 12, color: 'var(--ink-primary)', wordBreak: 'break-all' }}>
                      {status.windows_unc}
                    </code>
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => copyText(status.windows_unc, 'Windows 共享路径')}
                    >
                      <Copy size={12} />
                      复制
                    </button>
                  </div>
                </div>

                <div>
                  <div style={{ fontSize: 11, fontWeight: 600, color: 'var(--ink-secondary)', marginBottom: 5 }}>
                    macOS Finder (⌘K) / 通用 WebDAV 地址
                  </div>
                  <div
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: 8,
                      background: 'var(--bg-surface)',
                      border: '1px solid var(--border-hairline)',
                      borderRadius: 6,
                      padding: '6px 8px 6px 10px',
                    }}
                  >
                    <code className="mono" style={{ flex: 1, fontSize: 12, color: 'var(--ink-primary)', wordBreak: 'break-all' }}>
                      {status.webdav_url}
                    </code>
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => copyText(status.webdav_url, 'WebDAV 地址')}
                    >
                      <Copy size={12} />
                      复制
                    </button>
                  </div>
                </div>
              </div>

              {/* Direct Drag-and-Drop Upload Zone */}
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
                    background: dragOver ? 'var(--accent-soft)' : 'var(--bg-canvas)',
                    borderRadius: 8,
                    padding: '16px',
                    textAlign: 'center',
                    display: 'flex',
                    flexDirection: 'column',
                    alignItems: 'center',
                    gap: 6,
                    transition: 'border-color 0.15s ease, background 0.15s ease',
                  }}
                >
                  <UploadCloud size={20} color="var(--accent)" strokeWidth={1.8} />
                  <div style={{ fontSize: 13, fontWeight: 600, color: 'var(--ink-primary)' }}>
                    {uploading ? uploadProgress : '拖拽无损音频到这里直接上传'}
                  </div>
                  <div style={{ fontSize: 11, color: 'var(--ink-muted)', marginBottom: 4 }}>
                    支持 FLAC / WAV / ALAC / MP3 / LRC，不限单文件体积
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
                    选择本地文件
                  </button>
                </div>
              )}
            </>
          )}
        </div>

        <div className="modal-footer">
          <button type="button" className="btn" onClick={onClose}>
            完成
          </button>
        </div>
      </div>
    </div>
  );
};
