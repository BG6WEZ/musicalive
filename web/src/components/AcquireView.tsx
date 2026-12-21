import React, { useEffect, useState } from 'react';
import {
  CheckCircle2,
  Disc3,
  Download,
  Link2,
  Music,
  RefreshCw,
  RotateCcw,
  Search,
  Trash2,
} from 'lucide-react';
import type { SqAlbumSearchItem, SqDownloadTask, SqSearchItem } from '../types';
import { serverApi } from '../api/client';

interface Props {
  mode: 'acquire' | 'tasks';
  acquireEnabled?: boolean;
  initialQuery?: string;
  initialUrl?: string;
  onNotify: (msg: string, isErr?: boolean) => void;
  onLibraryChanged: () => void;
  onSwitchToTasks: () => void;
}

const PLUGINS = [
  { id: 'qqvip', label: 'QQ 音乐 VIP' },
  { id: 'netease', label: '网易云音乐' },
  { id: 'kw', label: '酷我音乐' },
  { id: 'mg', label: '咪咕音乐' },
  { id: 'tidal', label: 'Tidal' },
];

const RemoteCover: React.FC<{ pic?: string; alt: string }> = ({ pic, alt }) => {
  const [failed, setFailed] = useState(false);
  if (!pic || failed) {
    return (
      <div className="remote-cover-box">
        <Disc3 size={28} strokeWidth={1.5} />
      </div>
    );
  }
  return (
    <div className="remote-cover-box">
      <img
        src={serverApi.acquireImageProxyUrl(pic)}
        alt={alt}
        loading="lazy"
        onError={() => setFailed(true)}
      />
    </div>
  );
};

export const AcquireView: React.FC<Props> = ({
  mode,
  acquireEnabled = true,
  initialQuery = '',
  initialUrl = '',
  onNotify,
  onLibraryChanged,
  onSwitchToTasks,
}) => {
  const [searchType, setSearchType] = useState<'song' | 'album'>('song');
  const [keyword, setKeyword] = useState(initialQuery);
  const [plugName, setPlugName] = useState('qqvip');
  const [searching, setSearching] = useState(false);
  const [results, setResults] = useState<SqSearchItem[]>([]);
  const [albumResults, setAlbumResults] = useState<SqAlbumSearchItem[]>([]);
  const [downloadingAlbumIds, setDownloadingAlbumIds] = useState<Set<string>>(new Set());
  const [queuedAlbumIds, setQueuedAlbumIds] = useState<Set<string>>(new Set());

  const [playlistUrl, setPlaylistUrl] = useState(initialUrl);
  const [parsing, setParsing] = useState(false);
  const [cleanedUrl, setCleanedUrl] = useState('');
  const [parsedList, setParsedList] = useState<any[]>([]);
  const [confirming, setConfirming] = useState(false);

  const [tasks, setTasks] = useState<SqDownloadTask[]>([]);
  const [tasksLoading, setTasksLoading] = useState(false);
  const [statusFilter, setStatusFilter] = useState('');

  useEffect(() => {
    if (acquireEnabled && initialQuery) {
      setKeyword(initialQuery);
      doSearch(initialQuery, plugName, searchType);
    }
  }, [initialQuery, acquireEnabled]);

  useEffect(() => {
    if (acquireEnabled && initialUrl) {
      setPlaylistUrl(initialUrl);
      doParseUrl(initialUrl);
    }
  }, [initialUrl, acquireEnabled]);

  const loadTasks = async (st = statusFilter) => {
    setTasksLoading(true);
    try {
      const res = await serverApi.acquireTasks(1, 50, st);
      const records = res?.data?.records || res?.data || [];
      setTasks(Array.isArray(records) ? records : []);
    } catch (err: any) {
      onNotify(`获取下载队列失败：${err.message}`, true);
    } finally {
      setTasksLoading(false);
    }
  };

  useEffect(() => {
    if (acquireEnabled && mode === 'tasks') {
      loadTasks(statusFilter);
    }
  }, [mode, statusFilter, acquireEnabled]);

  useEffect(() => {
    if (!acquireEnabled || mode !== 'tasks') return;
    const hasActive = tasks.some(
      (t) => t.downloadStatus === 'waiting' || t.downloadStatus === 'loading'
    );
    if (!hasActive) return;
    const timer = setInterval(() => {
      loadTasks(statusFilter);
    }, 5000);
    return () => clearInterval(timer);
  }, [acquireEnabled, mode, statusFilter, tasks]);

  const doSearch = async (kw = keyword, plug = plugName, kind = searchType) => {
    if (!kw.trim()) return;
    setSearching(true);
    try {
      if (kind === 'album') {
        const res = await serverApi.acquireSearchAlbums(kw.trim(), plug, 1, 24);
        const list = res?.data?.records || res?.data?.list || res?.data || [];
        const normalized: SqAlbumSearchItem[] = (Array.isArray(list) ? list : []).map((item: any) => ({
          id: String(item.albumid || item.albumId || item.id || ''),
          albumName: item.albumName || item.name || '未知专辑',
          artistName: Array.isArray(item.artistName)
            ? item.artistName.join(' / ')
            : item.artistName || item.artist || '未知歌手',
          pic: item.pic || item.dataInfo?.picUrl || item.dataInfo?.blurPicUrl || '',
          plugName: item.plugName || plug,
          songCount: item.total ?? item.dataInfo?.size ?? null,
          raw: { ...item, plugName: item.plugName || plug },
        }));
        setAlbumResults(normalized);
        if (normalized.length === 0) {
          onNotify(`在 ${plug} 中未搜到相关专辑，可切换其他音源重试`);
        }
      } else {
        const res = await serverApi.acquireSearch(kw.trim(), plug, 1, 25);
        const list = res?.data?.records || res?.data?.list || res?.data || [];
        const normalized: SqSearchItem[] = (Array.isArray(list) ? list : []).map((item: any) => ({
          id: String(item.id || item.musicId || ''),
          name: item.name || item.musicName || '未知曲目',
          artistName: Array.isArray(item.artistName)
            ? item.artistName.join(' / ')
            : item.artistName || item.artist || '未知歌手',
          albumName: item.albumName || item.album || '',
          plugName: item.plugName || plug,
          pic: item.pic || '',
          brTypes: Array.isArray(item.brTypes) ? item.brTypes : [],
          raw: { ...item, plugName: item.plugName || plug },
        }));
        setResults(normalized);
        if (normalized.length === 0) {
          onNotify(`在 ${plug} 中未搜到相关歌曲，可切换其他音源重试`);
        }
      }
    } catch (err: any) {
      onNotify(`${kind === 'album' ? '搜索专辑' : '全网搜歌'}失败：${err.message}`, true);
    } finally {
      setSearching(false);
    }
  };

  const handleDownloadOne = async (item: SqSearchItem) => {
    try {
      const res = await serverApi.acquireDownloadSong(item.raw);
      if (res?.code === 200) {
        onNotify(`已加入无损下载队列：${item.name} — ${item.artistName}`);
      } else {
        onNotify(res?.msg || '下发下载失败', true);
      }
    } catch (err: any) {
      onNotify(`下载失败：${err.message}`, true);
    }
  };

  const handleDownloadAlbum = async (alb: SqAlbumSearchItem) => {
    const key = `${alb.plugName}-${alb.id}`;
    setDownloadingAlbumIds((prev) => new Set(prev).add(key));
    try {
      const res = await serverApi.acquireDownloadAlbum(alb.raw);
      if (res?.code === 200) {
        setQueuedAlbumIds((prev) => new Set(prev).add(key));
        onNotify(`整张专辑已加入下载队列：《${alb.albumName}》— ${alb.artistName}`);
      } else {
        onNotify(res?.msg || '下发整张专辑下载失败', true);
      }
    } catch (err: any) {
      onNotify(`整张专辑下载失败：${err.message}`, true);
    } finally {
      setDownloadingAlbumIds((prev) => {
        const next = new Set(prev);
        next.delete(key);
        return next;
      });
    }
  };

  const doParseUrl = async (raw = playlistUrl) => {
    if (!raw.trim()) return;
    setParsing(true);
    setCleanedUrl('');
    setParsedList([]);
    try {
      const res = await serverApi.acquireParseUrl(raw.trim());
      setCleanedUrl(res.cleaned_url);
      const body = res.result;
      if (body?.code === 200 && Array.isArray(body?.data)) {
        setParsedList(body.data);
        onNotify(`解析成功，共发现 ${body.data.length} 首曲目，确认后即可批量入库`);
      } else {
        onNotify(body?.msg || '歌单解析返回空数据，请检查链接或登录状态', true);
      }
    } catch (err: any) {
      onNotify(`解析失败：${err.message}`, true);
    } finally {
      setParsing(false);
    }
  };

  const handleConfirmBatch = async () => {
    if (parsedList.length === 0) return;
    setConfirming(true);
    try {
      const res = await serverApi.acquireConfirmUrl(parsedList);
      if (res?.code === 200) {
        onNotify(`已将 ${parsedList.length} 首曲目提交至采集引擎，完成后自动写入曲库目录`);
        setParsedList([]);
        onSwitchToTasks();
      } else {
        onNotify(res?.msg || '提交批量下载失败', true);
      }
    } catch (err: any) {
      onNotify(`提交失败：${err.message}`, true);
    } finally {
      setConfirming(false);
    }
  };

  if (!acquireEnabled) {
    return (
      <>
        <div className="page-header">
          <div>
            <h1 className="page-title">在线采集模块未启用</h1>
            <div className="page-meta" style={{ marginTop: 4 }}>
              当前运行在纯本地核心模式，仅管理已有曲库、转码导出与硬件同步
            </div>
          </div>
        </div>
        <div className="sheet" style={{ padding: 20, display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div style={{ fontSize: 13, color: 'var(--ink-secondary)', maxWidth: '68ch', lineHeight: 1.7 }}>
            如需启用可选的在线搜索与歌单解析功能，请在部署目录的 <span className="mono">.env</span> 中设置{' '}
            <span className="mono">ENABLE_ACQUIRE=true</span>，并使用带采集 profile 的编排命令启动：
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
            {`docker compose --profile acquire up -d`}
          </pre>
        </div>
      </>
    );
  }

  if (mode === 'tasks') {
    return (
      <>
        <div className="page-header">
          <div>
            <h1 className="page-title">下载任务队列</h1>
            <div className="page-meta" style={{ marginTop: 4 }}>
              由可选采集引擎（SqMusic）执行下载，完成后自动写入曲库目录
            </div>
          </div>
          <div style={{ display: 'flex', gap: 8 }}>
            <select
              className="field-select"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
            >
              <option value="">全部状态</option>
              <option value="waiting">等待中</option>
              <option value="loading">下载中</option>
              <option value="success">已完成</option>
              <option value="error">失败</option>
            </select>
            <button type="button" className="btn btn-sm" onClick={() => loadTasks(statusFilter)}>
              <RefreshCw size={14} />
              刷新队列
            </button>
            <button
              type="button"
              className="btn btn-sm"
              onClick={async () => {
                try {
                  await serverApi.acquireClearSuccess();
                  onNotify('已清理已完成的下载记录');
                  loadTasks(statusFilter);
                } catch (err: any) {
                  onNotify(`清理失败：${err.message}`, true);
                }
              }}
            >
              清理已完成
            </button>
            <button
              type="button"
              className="btn btn-sm"
              onClick={async () => {
                await serverApi.rescan();
                onLibraryChanged();
                onNotify('已重新扫描曲库目录并同步索引');
              }}
            >
              同步到曲库
            </button>
          </div>
        </div>

        <div className="sheet">
          {tasksLoading ? (
            <div style={{ padding: 16, display: 'flex', flexDirection: 'column', gap: 10 }}>
              {[1, 2, 3, 4].map((n) => <div key={n} className="skeleton" style={{ height: 34 }} />)}
            </div>
          ) : tasks.length === 0 ? (
            <div className="empty-state">暂无匹配的下载任务记录</div>
          ) : (
            <table className="data-table">
              <thead>
                <tr>
                  <th>曲目</th>
                  <th>歌手 / 专辑</th>
                  <th style={{ width: 92 }}>音源</th>
                  <th style={{ width: 120 }}>音质档位</th>
                  <th style={{ width: 96 }}>状态</th>
                  <th style={{ width: 88, textAlign: 'right' }}>操作</th>
                </tr>
              </thead>
              <tbody>
                {tasks.map((t) => (
                  <tr key={t.id}>
                    <td className="track-title">{t.downloadMusicname}</td>
                    <td>
                      <div>{t.downloadArtistname}</div>
                      <div className="track-sub">{t.downloadAlbumname}</div>
                    </td>
                    <td className="mono" style={{ fontSize: 12 }}>{t.downloadPlugName}</td>
                    <td className="mono" style={{ fontSize: 11 }}>{t.downloadBrType}</td>
                    <td>
                      {t.downloadStatus === 'success' || t.downloadStatus === 'supplement_success' ? (
                        <span className="tag-ok">已完成</span>
                      ) : t.downloadStatus === 'error' ? (
                        <span className="tag-err" title={t.downloadMsg}>失败</span>
                      ) : (
                        <span className="tag-warn">{t.downloadStatus}</span>
                      )}
                    </td>
                    <td style={{ textAlign: 'right' }}>
                      <button
                        type="button"
                        className="icon-btn"
                        title="重试下载"
                        onClick={async () => {
                          await serverApi.acquireRetryTask(t.id);
                          onNotify(`已重新触发下载：${t.downloadMusicname}`);
                          loadTasks(statusFilter);
                        }}
                      >
                        <RotateCcw size={14} />
                      </button>
                      <button
                        type="button"
                        className="icon-btn"
                        title="删除记录"
                        onClick={async () => {
                          await serverApi.acquireDeleteTask(t.id);
                          loadTasks(statusFilter);
                        }}
                      >
                        <Trash2 size={14} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </>
    );
  }

  return (
    <>
      <div className="page-header">
        <div>
          <h1 className="page-title">全网采集与歌单解析</h1>
          <div className="page-meta" style={{ marginTop: 4 }}>
            支持单曲搜索、整张专辑搜索与一键下载，以及 QQ 音乐 / 网易云歌单自动清洗解析
          </div>
        </div>
      </div>

      {/* Playlist URL Parser */}
      <div className="sheet" style={{ padding: 16, display: 'flex', flexDirection: 'column', gap: 12 }}>
        <div style={{ fontWeight: 600, display: 'flex', alignItems: 'center', gap: 6 }}>
          <Link2 size={15} color="var(--accent)" />
          粘贴 QQ 音乐 / 网易云 / 酷我歌单链接一键解析
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          <input
            className="field-input"
            style={{ flex: 1 }}
            placeholder="直接粘贴分享链接（含 i2.y.qq.com 或 ?ADTAG 参数，网关会自动清洗为纯净歌单地址）"
            value={playlistUrl}
            onChange={(e) => setPlaylistUrl(e.target.value)}
          />
          <button
            type="button"
            className="btn btn-primary"
            disabled={parsing || !playlistUrl.trim()}
            onClick={() => doParseUrl(playlistUrl)}
          >
            {parsing ? '解析中…' : '解析歌单'}
          </button>
        </div>

        {cleanedUrl && cleanedUrl !== playlistUrl.trim() && (
          <div style={{ fontSize: 12, color: 'var(--state-ok)', display: 'flex', alignItems: 'center', gap: 6 }}>
            <CheckCircle2 size={14} />
            已自动清洗链接参数：<span className="mono">{cleanedUrl}</span>
          </div>
        )}

        {parsedList.length > 0 && (
          <div style={{ borderTop: '1px solid var(--border-hairline)', paddingTop: 12 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
              <span style={{ fontWeight: 600 }}>已解析出 {parsedList.length} 首曲目</span>
              <button
                type="button"
                className="btn btn-sm btn-primary"
                disabled={confirming}
                onClick={handleConfirmBatch}
              >
                <Download size={14} />
                {confirming ? '提交中…' : `确认下载全部 ${parsedList.length} 首无损`}
              </button>
            </div>
            <div style={{ maxHeight: 220, overflowY: 'auto', border: '1px solid var(--border-hairline)', borderRadius: 4 }}>
              <table className="data-table">
                <tbody>
                  {parsedList.slice(0, 50).map((m: any, i: number) => (
                    <tr key={m.id || i}>
                      <td className="mono" style={{ width: 42, fontSize: 11 }}>{i + 1}</td>
                      <td className="track-title">{m.musicName || m.name}</td>
                      <td>{Array.isArray(m.musicArtists) ? m.musicArtists.join(' / ') : m.musicArtists}</td>
                      <td className="track-sub">{m.musicAlbum}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>

      {/* Song / Album Search */}
      <div className="sheet" style={{ padding: 16, display: 'flex', flexDirection: 'column', gap: 14 }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10, flexWrap: 'wrap' }}>
          <div className="search-mode-tabs" role="tablist" aria-label="搜索模式">
            <button
              type="button"
              className={`browse-chip${searchType === 'song' ? ' active' : ''}`}
              onClick={() => {
                setSearchType('song');
                if (keyword.trim()) doSearch(keyword, plugName, 'song');
              }}
            >
              <Music size={12} style={{ marginRight: 4, verticalAlign: '-2px' }} />
              搜单曲
            </button>
            <button
              type="button"
              className={`browse-chip${searchType === 'album' ? ' active' : ''}`}
              onClick={() => {
                setSearchType('album');
                if (keyword.trim()) doSearch(keyword, plugName, 'album');
              }}
            >
              <Disc3 size={12} style={{ marginRight: 4, verticalAlign: '-2px' }} />
              搜专辑（整张下载）
            </button>
          </div>
          {searchType === 'album' && queuedAlbumIds.size > 0 && (
            <button type="button" className="btn btn-sm" onClick={onSwitchToTasks}>
              查看下载队列 ({queuedAlbumIds.size})
            </button>
          )}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            doSearch();
          }}
          style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}
        >
          <select
            className="field-select"
            value={plugName}
            onChange={(e) => setPlugName(e.target.value)}
          >
            {PLUGINS.map((p) => (
              <option key={p.id} value={p.id}>{p.label}</option>
            ))}
          </select>
          <input
            className="field-input"
            style={{ flex: 1, minWidth: 220 }}
            placeholder={
              searchType === 'album'
                ? '输入专辑名或歌手搜索专辑，支持封面预览与整张一键下载…'
                : '输入歌名或歌手搜索无损音源…'
            }
            value={keyword}
            onChange={(e) => setKeyword(e.target.value)}
          />
          <button type="submit" className="btn btn-primary" disabled={searching || !keyword.trim()}>
            <Search size={14} />
            {searching ? '搜索中…' : searchType === 'album' ? '搜索专辑' : '全网搜索'}
          </button>
        </form>

        {searchType === 'album' && albumResults.length > 0 && (
          <div className="album-strip">
            {albumResults.map((alb) => {
              const key = `${alb.plugName}-${alb.id}`;
              const isBusy = downloadingAlbumIds.has(key);
              const isQueued = queuedAlbumIds.has(key);
              return (
                <div key={key} className="album-card" style={{ cursor: 'default' }}>
                  <RemoteCover pic={alb.pic} alt={alb.albumName} />
                  <div className="album-title" title={alb.albumName}>{alb.albumName}</div>
                  <div className="album-sub" title={alb.artistName}>
                    {alb.artistName}
                    {alb.songCount ? ` · ${alb.songCount} 首` : ''}
                  </div>
                  <button
                    type="button"
                    className={`btn btn-sm${isQueued ? '' : ' btn-primary'}`}
                    style={{ marginTop: 8, width: '100%' }}
                    disabled={isBusy}
                    onClick={() => handleDownloadAlbum(alb)}
                  >
                    {isQueued ? (
                      <>
                        <CheckCircle2 size={13} />
                        已加入下载队列
                      </>
                    ) : (
                      <>
                        <Download size={13} />
                        {isBusy ? '提交中…' : '一键下载整张'}
                      </>
                    )}
                  </button>
                </div>
              );
            })}
          </div>
        )}

        {searchType === 'song' && results.length > 0 && (
          <table className="data-table">
            <thead>
              <tr>
                <th>曲目</th>
                <th>歌手</th>
                <th>专辑</th>
                <th style={{ width: 120, textAlign: 'right' }}>下载</th>
              </tr>
            </thead>
            <tbody>
              {results.map((item) => (
                <tr key={`${item.plugName}-${item.id}`}>
                  <td className="track-title">{item.name}</td>
                  <td>{item.artistName}</td>
                  <td className="track-sub">{item.albumName}</td>
                  <td style={{ textAlign: 'right' }}>
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => handleDownloadOne(item)}
                    >
                      <Download size={13} />
                      无损入库
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </>
  );
};
