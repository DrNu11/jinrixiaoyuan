import { useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, Ban, RotateCcw, ScanEye, Wifi, WifiOff } from 'lucide-react'
import { api, ApiError } from '../api/client'
import { PulseTrack } from '../components/PulseTrack'
import { StatusBadge } from '../components/StatusBadge'
import { useToast } from '../components/Toast'
import { useTaskStream } from '../hooks/useTaskStream'
import type { TaskLog, TaskStatus } from '../api/types'

/** 任务详情：脉冲轨道 + 时间线 + 实时日志。 */
export function TaskDetail() {
  const { uid } = useParams<{ uid: string }>()
  const qc = useQueryClient()
  const toast = useToast()
  const logBoxRef = useRef<HTMLDivElement>(null)

  const { data, isLoading } = useQuery({
    queryKey: ['task', uid], queryFn: () => api.task(uid!), enabled: !!uid,
  })
  const stream = useTaskStream(uid)

  // 实时状态优先，回落到查询结果
  const status: TaskStatus = stream.status ?? data?.status ?? 'pending'
  const step = stream.step || data?.current_step || ''

  // 合并：历史日志（来自查询）+ 实时增量（来自 SSE），按 seq 去重排序
  const merged: TaskLog[] = (() => {
    const map = new Map<number, TaskLog>()
    for (const l of data?.logs ?? []) map.set(l.seq, l)
    for (const l of stream.logs) map.set(l.seq, l)
    return [...map.values()].sort((a, b) => a.seq - b.seq)
  })()

  // 日志自动滚到底（仅在用户未手动上滚时）
  useEffect(() => {
    const el = logBoxRef.current
    if (!el) return
    const nearBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 80
    if (nearBottom) el.scrollTop = el.scrollHeight
  }, [merged.length])

  const cancel = useMutation({
    mutationFn: () => api.cancelTask(uid!),
    onSuccess: (r) => { toast('info', r.message); qc.invalidateQueries({ queryKey: ['task', uid] }) },
    onError: (e) => toast('error', e instanceof ApiError ? e.message : '取消失败'),
  })
  const retry = useMutation({
    mutationFn: () => api.retryTask(uid!),
    onSuccess: (t) => { toast('success', '已创建重试任务'); qc.invalidateQueries({ queryKey: ['tasks'] }); window.location.assign(`/tasks/${t.task_uid}`) },
    onError: (e) => toast('error', e instanceof ApiError ? e.message : '重试失败'),
  })

  // ---- 验证码：脚本出图后暂停，等这里提交格子号 ----
  const [tiles, setTiles] = useState('')
  const [captchaSent, setCaptchaSent] = useState(false)
  const [imgRetry, setImgRetry] = useState(0)
  const captchaTarget = stream.captchaTarget

  // 新一次挑战（目标名变化）时重置输入与图片重试计数
  useEffect(() => { setTiles(''); setCaptchaSent(false); setImgRetry(0) }, [captchaTarget])

  const sendCaptcha = useMutation({
    mutationFn: (t: string) => api.submitCaptcha(uid!, t),
    onSuccess: (r) => { toast('success', r.message); setCaptchaSent(true) },
    onError: (e) => toast('error', e instanceof ApiError ? e.message : '提交失败'),
  })

  if (isLoading) return <div style={{ color: 'var(--text-secondary)' }}>加载中…</div>
  if (!data) return <div style={{ color: 'var(--danger)' }}>任务不存在</div>

  const fmt = (s: string | null) => s ? new Date(s).toLocaleString('zh-CN') : '—'
  const dur = stream.durationMs ?? data.duration_ms
  const durText = dur != null ? `${(dur / 1000).toFixed(1)} 秒` : '—'
  const active = status === 'pending' || status === 'running'

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
        <Link to="/history" className="btn btn-ghost btn-sm"><ArrowLeft size={14} /> 返回</Link>
        <h1 style={{ fontSize: 20, fontWeight: 600, margin: 0 }}>任务详情</h1>
        <StatusBadge status={status} />
        <div style={{ flex: 1 }} />
        {active && (
          <button className="btn btn-danger btn-sm" onClick={() => cancel.mutate()}
                  disabled={cancel.isPending}>
            <Ban size={14} /> 取消
          </button>
        )}
        {!active && (
          <button className="btn btn-ghost btn-sm" onClick={() => retry.mutate()}
                  disabled={retry.isPending}>
            <RotateCcw size={14} /> 重试
          </button>
        )}
      </div>

      {/* 视觉记忆点：状态脉冲轨道 */}
      <div className="card" style={{ padding: 24 }}>
        <PulseTrack status={status} step={step}
                    errorMessage={stream.errorMessage || data.error_message} />
      </div>

      {/* 验证码面板：脚本出图后暂停，等这里报格子号 */}
      {captchaTarget && !captchaSent && (
        <div className="card" style={{ padding: 20, borderColor: 'var(--accent)',
                                       borderWidth: 1, borderStyle: 'solid' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 12 }}>
            <ScanEye size={16} style={{ color: 'var(--accent)' }} />
            <span style={{ fontWeight: 600 }}>
              需要验证码 —— 请选出所有【{captchaTarget}】
            </span>
          </div>
          <img src={`/api/v1/tasks/${uid}/captcha?n=${imgRetry}`} alt="验证码拼图"
               style={{ width: '100%', maxWidth: 600, borderRadius: 10, display: 'block',
                        background: '#141414' }}
               onError={() => setImgRetry((n) => (n < 6 ? n + 1 : n))} />
          <div style={{ fontSize: 12, color: 'var(--text-secondary)', margin: '10px 0 12px' }}>
            3×3 从左到右、从上到下编号 <b>0–8</b>。填包含目标的格子号，空格分隔。
          </div>
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
            <input className="input" style={{ flex: '1 1 180px' }} placeholder="例如：1 3 4"
                   value={tiles} onChange={(e) => setTiles(e.target.value)}
                   onKeyDown={(e) => { if (e.key === 'Enter' && tiles.trim()) sendCaptcha.mutate(tiles) }} />
            <button className="btn btn-primary" disabled={sendCaptcha.isPending}
                    onClick={() => sendCaptcha.mutate(tiles)}>
              {sendCaptcha.isPending ? '提交中…' : '提交'}
            </button>
            <button className="btn btn-ghost" disabled={sendCaptcha.isPending}
                    onClick={() => sendCaptcha.mutate('')}>放弃</button>
          </div>
        </div>
      )}
      {captchaTarget && captchaSent && (
        <div className="card card-quiet" style={{ padding: 16, fontSize: 13 }}>
          已提交格子号，脚本正在验证…（若失败会自动换一张图重来）
        </div>
      )}

      <div className="card" style={{ padding: 20 }}>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(180px,1fr))',
                      gap: 16, fontSize: 13 }}>
          <div><div className="label" style={{ marginBottom: 4 }}>任务 ID</div>
               <code style={{ fontSize: 12 }}>{data.task_uid}</code></div>
          <div><div className="label" style={{ marginBottom: 4 }}>账号</div>{data.account_label}</div>
          <div><div className="label" style={{ marginBottom: 4 }}>模式</div>
               {data.dry_run ? '演练' : '真实提交'}</div>
          <div><div className="label" style={{ marginBottom: 4 }}>开始</div>{fmt(data.started_at)}</div>
          <div><div className="label" style={{ marginBottom: 4 }}>结束</div>{fmt(data.finished_at)}</div>
          <div><div className="label" style={{ marginBottom: 4 }}>耗时</div>{durText}</div>
          <div><div className="label" style={{ marginBottom: 4 }}>重试次数</div>{data.retry_count}</div>
          {data.retry_of && (
            <div><div className="label" style={{ marginBottom: 4 }}>重试自</div>
                 <Link to={`/tasks/${data.retry_of}`} style={{ color: 'var(--accent)', fontSize: 12 }}>
                   {data.retry_of.slice(0, 8)}…
                 </Link></div>
          )}
        </div>
      </div>

      <div className="card">
        <div style={{ padding: '14px 20px', borderBottom: '1px solid var(--border)',
                      display: 'flex', alignItems: 'center', gap: 8 }}>
          <span style={{ fontWeight: 500 }}>实时日志</span>
          <div style={{ flex: 1 }} />
          <span style={{ fontSize: 12, color: 'var(--text-secondary)',
                         display: 'inline-flex', alignItems: 'center', gap: 6 }}>
            {stream.connected
              ? <><Wifi size={13} color="var(--success)" /> 已连接</>
              : <><WifiOff size={13} color="var(--text-secondary)" /> 未连接</>}
          </span>
        </div>
        <div style={{ padding: 16 }}>
          <div className="log-view" ref={logBoxRef}>
            {merged.length === 0
              ? <div style={{ color: 'var(--text-secondary)' }}>暂无日志…</div>
              : merged.map((l) => (
                  <div className="log-line" key={l.seq}>
                    <span className="log-seq">{l.seq}</span>
                    <span className={`log-${l.level}`}>{l.message}</span>
                  </div>
                ))}
          </div>
        </div>
      </div>
    </div>
  )
}
