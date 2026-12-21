import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  HardDrive,
  Link2,
  RefreshCw,
  ShieldCheck,
  Terminal,
  Usb,
} from 'lucide-react';
import type { BridgeDevice, RemovableCandidate } from '../types';
import { formatBytes, formatDuration, serverApi } from '../api/client';

interface Props {
  bridgeOnline: boolean;
  ffmpegAvailable: boolean;
  devices: BridgeDevice[];
  removableCandidates: RemovableCandidate[];
  onRefresh: () => void;
  onBindFiio: (driveLetter: string, unbind?: boolean) => void;
  onSelectDeviceForSync: (deviceId: string) => void;
}

export const DevicesView: React.FC<Props> = ({
  bridgeOnline,
  ffmpegAvailable,
  devices,
  removableCandidates,
  onRefresh,
  onBindFiio,
  onSelectDeviceForSync,
}) => {
  const [bridgePkg, setBridgePkg] = useState<{
    available: boolean;
    filename: string;
    size_bytes: number;
    download_url: string | null;
    external: boolean;
  } | null>(null);

  useEffect(() => {
    serverApi
      .bridgeInfo()
      .then(setBridgePkg)
      .catch(() => setBridgePkg(null));
  }, []);

  return (
    <>
      <div className="page-header">
        <div>
          <h1 className="page-title">便携硬件与 USB 设备中心</h1>
          <div className="page-meta" style={{ marginTop: 4 }}>
            通过本机同步桥接助手（127.0.0.1:19527）实时识别 iPod Classic 与飞傲 X5 III
          </div>
        </div>
        <button type="button" className="btn btn-sm" onClick={onRefresh}>
          <RefreshCw size={14} />
          重新扫描 USB 设备
        </button>
      </div>

      {!bridgeOnline ? (
        <div className="sheet" style={{ padding: 20, display: 'flex', flexDirection: 'column', gap: 14 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 700, color: 'var(--state-warn)' }}>
            <Terminal size={18} />
            本机同步桥接助手未启动
          </div>
          <div style={{ fontSize: 13, color: 'var(--ink-secondary)', maxWidth: '68ch', lineHeight: 1.65 }}>
            浏览器出于安全沙箱无法直接访问本机 USB 端口。请在连接 iPod Classic 或飞傲 X5 III 的电脑上运行同步助手，启动后将在系统托盘驻留并自动识别已插入的设备：
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
            {bridgePkg?.available && bridgePkg.download_url ? (
              <a
                href={bridgePkg.download_url}
                download={bridgePkg.external ? undefined : bridgePkg.filename}
                target={bridgePkg.external ? '_blank' : undefined}
                rel={bridgePkg.external ? 'noreferrer' : undefined}
                className="btn btn-primary"
                style={{ textDecoration: 'none' }}
              >
                <Download size={14} />
                下载 Windows 托盘版 {bridgePkg.filename}
                {bridgePkg.size_bytes > 0 ? ` (${formatBytes(bridgePkg.size_bytes)})` : ''}
              </a>
            ) : (
              <span className="spec-badge">
                提示：运行 bridge/build-win-exe.ps1 打包后放入 DATA_DIR/downloads/ 即可在此直接下载
              </span>
            )}
          </div>

          <div style={{ fontSize: 12, color: 'var(--ink-muted)' }}>
            或使用源码脚本启动（支持 Windows / macOS / Linux）：
          </div>
          <pre
            className="mono"
            style={{
              background: 'var(--bg-subtle)',
              border: '1px solid var(--border-hairline)',
              borderRadius: 6,
              padding: 12,
              fontSize: 12,
              overflowX: 'auto',
              margin: 0,
            }}
          >
            {`# Windows (PowerShell)\npowershell -ExecutionPolicy Bypass -File ".\\bridge\\start-bridge.ps1"\n\n# macOS / Linux\npython3 -m bridge.tray_app --headless`}
          </pre>
        </div>
      ) : (
        <>
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
            <span className="tag-ok">
              <CheckCircle2 size={13} />
              本机同步桥接助手在线 (127.0.0.1:19527)
            </span>
            <span className={ffmpegAvailable ? 'tag-ok' : 'tag-warn'}>
              <ShieldCheck size={13} />
              {ffmpegAvailable ? 'FFmpeg 16-bit ALAC 转码引擎就绪' : '未检测到 FFmpeg'}
            </span>
          </div>

          {devices.length === 0 ? (
            <div className="sheet empty-state">
              <Usb size={28} color="var(--ink-muted)" />
              <div style={{ fontWeight: 600, color: 'var(--ink-primary)' }}>
                暂未检测到已连接的 iPod Classic 或飞傲 X5 III
              </div>
              <div style={{ fontSize: 12 }}>
                将设备插入 Windows USB 接口后，页面将在 3 秒内自动感知并弹出状态胶囊。
              </div>
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
              {devices.map((dev) => (
                <div key={dev.id} className="sheet" style={{ padding: 16, display: 'flex', flexDirection: 'column', gap: 12 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 12, flexWrap: 'wrap' }}>
                    <div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                        <span style={{ fontWeight: 700, fontSize: 16 }}>{dev.name}</span>
                        <span className="spec-badge">{dev.model}</span>
                        {dev.status === 'ready' ? (
                          <span className="tag-ok">已挂载就绪 ({dev.drive_letter})</span>
                        ) : (
                          <span className="tag-warn">
                            <AlertTriangle size={12} />
                            已接入但未出盘符 ({dev.problem?.code || dev.status})
                          </span>
                        )}
                      </div>
                      <div className="mono" style={{ fontSize: 12, color: 'var(--ink-secondary)', marginTop: 6 }}>
                        同步规格：{dev.sync_format}
                        {dev.firewire_guid ? ` · FirewireGuid: ${dev.firewire_guid}` : ''}
                        {dev.size_bytes > 0 ? ` · 可用 ${formatBytes(dev.free_bytes)} / ${formatBytes(dev.size_bytes)}` : ''}
                      </div>
                    </div>

                    <div style={{ display: 'flex', gap: 8 }}>
                      {dev.status === 'ready' && (
                        <button
                          type="button"
                          className="btn btn-sm btn-primary"
                          onClick={() => onSelectDeviceForSync(dev.id)}
                        >
                          在右侧抽屉预览同步
                        </button>
                      )}
                      {dev.type === 'fiio_x5iii' && dev.drive_letter && (
                        <button
                          type="button"
                          className="btn btn-sm"
                          onClick={() => onBindFiio(dev.drive_letter!, true)}
                        >
                          解除绑定
                        </button>
                      )}
                    </div>
                  </div>

                  {dev.problem && (
                    <div className="info-block warn-block">
                      <div style={{ fontWeight: 700 }}>
                        硬件连接诊断：{dev.problem.description}
                      </div>
                      <div className="mono" style={{ fontSize: 11 }}>{dev.problem.instance_id}</div>
                      <ol style={{ margin: '4px 0 0 18px', padding: 0, lineHeight: 1.7 }}>
                        {dev.problem.recovery_steps.map((s, i) => (
                          <li key={i}>{s}</li>
                        ))}
                      </ol>
                    </div>
                  )}

                  {dev.status === 'ready' && dev.tracks.length > 0 && (
                    <div>
                      <div style={{ fontSize: 12, fontWeight: 600, color: 'var(--ink-secondary)', marginBottom: 6 }}>
                        设备当前已收录曲目（{dev.track_count} 首，展示前 20 首）
                      </div>
                      <div style={{ maxHeight: 220, overflowY: 'auto', border: '1px solid var(--border-hairline)', borderRadius: 4 }}>
                        <table className="data-table">
                          <tbody>
                            {dev.tracks.slice(0, 20).map((t) => (
                              <tr key={t.ipod_track_id}>
                                <td className="track-title">{t.title || '未命名'}</td>
                                <td>{t.artist}</td>
                                <td className="track-sub">{t.album}</td>
                                <td className="mono" style={{ textAlign: 'right', fontSize: 11 }}>
                                  {formatDuration(t.duration)}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  )}

                  {dev.backups.length > 0 && (
                    <div className="mono" style={{ fontSize: 11, color: 'var(--ink-secondary)' }}>
                      安全备份：已保存 {dev.backups.length} 份 iTunesDB 历史快照（最新：{dev.backups[0].filename}）
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}

          {removableCandidates.length > 0 && (
            <div className="sheet" style={{ padding: 16, display: 'flex', flexDirection: 'column', gap: 10 }}>
              <div style={{ fontWeight: 600, display: 'flex', alignItems: 'center', gap: 6 }}>
                <HardDrive size={15} color="var(--accent)" />
                检测到其他可移动盘 / TF 卡（可一键绑定为飞傲 X5 III 同步盘）
              </div>
              <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
                {removableCandidates.map((c) => (
                  <div
                    key={c.drive_letter}
                    className="info-block"
                    style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}
                  >
                    <div>
                      <div style={{ fontWeight: 600 }}>
                        {c.drive_letter} {c.label}
                      </div>
                      <div className="mono" style={{ fontSize: 11, color: 'var(--ink-secondary)' }}>
                        {c.filesystem} · 可用 {c.free_gb} GB / {c.size_gb} GB
                      </div>
                    </div>
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => onBindFiio(c.drive_letter)}
                    >
                      <Link2 size={13} />
                      绑定为飞傲 X5 III
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}
        </>
      )}
    </>
  );
};
