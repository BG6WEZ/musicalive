import React, { useEffect, useState } from 'react';
import { CheckCircle2, RefreshCw, Trash2 } from 'lucide-react';
import type { DuplicateGroup } from '../types';
import { formatBytes, serverApi } from '../api/client';

interface Props {
  onNotify: (msg: string, isErr?: boolean) => void;
  onLibraryChanged: () => void;
}

export const DedupView: React.FC<Props> = ({ onNotify, onLibraryChanged }) => {
  const [loading, setLoading] = useState(true);
  const [groups, setGroups] = useState<DuplicateGroup[]>([]);
  const [reclaimBytes, setReclaimBytes] = useState(0);
  const [cleaning, setCleaning] = useState(false);

  const runScan = async () => {
    setLoading(true);
    try {
      const res = await serverApi.dedupScan();
      setGroups(res.duplicate_groups);
      setReclaimBytes(res.reclaimable_bytes);
    } catch (err: any) {
      onNotify(`扫描重复文件失败：${err.message}`, true);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    runScan();
  }, []);

  const handleCleanAll = async () => {
    const ids = groups.flatMap((g) => g.items.filter((i) => i.id !== g.recommended_keep_id).map((i) => i.id));
    if (ids.length === 0) return;
    const ok = window.confirm(
      `确定要永久删除 ${ids.length} 首重复曲目（预计释放 ${formatBytes(reclaimBytes)}）吗？\n\n仅删除同专辑内低规格重复副本及同名 .lrc，此操作不可撤销。`
    );
    if (!ok) return;
    setCleaning(true);
    try {
      const res = await serverApi.dedupClean(ids);
      onNotify(`已安全清理 ${res.deleted_count} 首重复曲目，释放 ${formatBytes(res.freed_bytes)}`);
      await runScan();
      onLibraryChanged();
    } catch (err: any) {
      onNotify(`清理失败：${err.message}`, true);
    } finally {
      setCleaning(false);
    }
  };

  return (
    <>
      <div className="page-header">
        <div>
          <h1 className="page-title">曲库去重与整理</h1>
          <div className="page-meta" style={{ marginTop: 4 }}>
            自动识别同专辑内的重复音频文件，保留最高位深与最大体积版本（不同专辑/现场版不会被误判）
          </div>
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          <button type="button" className="btn btn-sm" onClick={runScan} disabled={loading}>
            <RefreshCw size={14} />
            重新检测
          </button>
          {groups.length > 0 && (
            <button
              type="button"
              className="btn btn-sm btn-danger"
              onClick={handleCleanAll}
              disabled={cleaning}
            >
              <Trash2 size={14} />
              {cleaning ? '清理中…' : `一键清理重复项（释放 ${formatBytes(reclaimBytes)}）`}
            </button>
          )}
        </div>
      </div>

      {loading ? (
        <div className="sheet" style={{ padding: 16 }}>
          <div className="skeleton" style={{ height: 64 }} />
        </div>
      ) : groups.length === 0 ? (
        <div className="sheet empty-state">
          <CheckCircle2 size={28} color="var(--state-ok)" strokeWidth={1.75} />
          <div style={{ fontWeight: 700, color: 'var(--ink-primary)' }}>曲库完全干净，无重复歌曲</div>
          <div style={{ fontSize: 12 }}>当前曲库中每首「歌名 + 歌手」均仅存唯一高质量版本。</div>
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          {groups.map((g) => (
            <div key={g.key} className="sheet">
              <div
                style={{
                  padding: '10px 14px',
                  background: 'var(--bg-subtle)',
                  borderBottom: '1px solid var(--border-hairline)',
                  fontWeight: 600,
                }}
              >
                {g.title} — {g.artist}
              </div>
              <table className="data-table">
                <tbody>
                  {g.items.map((item) => {
                    const keep = item.id === g.recommended_keep_id;
                    return (
                      <tr key={item.id}>
                        <td style={{ width: 96 }}>
                          {keep ? (
                            <span className="tag-ok">推荐保留</span>
                          ) : (
                            <span className="tag-warn">拟清理</span>
                          )}
                        </td>
                        <td className="mono" style={{ fontSize: 12 }}>{item.rel_path}</td>
                        <td style={{ width: 110 }}><span className="spec-badge">{item.spec_label}</span></td>
                        <td className="mono" style={{ width: 90, textAlign: 'right' }}>
                          {formatBytes(item.size_bytes)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          ))}
        </div>
      )}
    </>
  );
};
