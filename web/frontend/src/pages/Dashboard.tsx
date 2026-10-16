import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { AlertTriangle, CheckCircle2, Clock, PlayCircle } from 'lucide-react'
import { api } from '../api/client'
import { StatusBadge } from '../components/StatusBadge'

/** 数字卡片 */
function Stat({ label, value, hint, tone }: {
  label: string; value: string | number; hint?: string; tone?: 'ok' | 'warn' | 'err'
}) {
  const color = tone === 'ok' ? 'var(--success)' : tone === 'err' ? 'var(--danger)'
              : tone === 'warn' ? 'var(--warning)' : 'var(--text-primary)'
  return (
    <div className="card" style={{ padding: 20, flex: '1 1 180px', minWidth: 160 }}>
      <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginBottom: 8 }}>{label}</div>
      <div style={{ fontSize: 26, fontWeight: 600, color, letterSpacing: '-0.02em' }}>{value}</div>
      {hint && <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 6 }}>{hint}</div>}
    </div>
  )
}

export function Dashboard() {
  const { data, isLoading, error } = useQuery({
    queryKey: ['dashboard'], queryFn: api.dashboard, refetchInterval: 15000,
  })

  if (isLoading) return <div style={{ color: 'var(--text-secondary)' }}>加载中…</div>
  if (error || !data) return <div style={{ color: 'var(--danger)' }}>加载失败</div>

  const rate = `${(data.success_rate * 100).toFixed(0)}%`
  const fmt = (s: string | null) => s ? new Date(s).toLocaleString('zh-CN') : '—'

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between',
                    gap: 16, flexWrap: 'wrap' }}>
        <h1 style={{ fontSize: 24, fontWeight: 600, margin: 0, letterSpacing: '-0.02em' }}>概览</h1>
        <Link to="/tasks/new" className="btn btn-primary"><PlayCircle size={15} /> 执行任务</Link>
      </div>

      <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap' }}>
        <Stat label="今日任务" value={data.today_total} />
        <Stat label="成功" value={data.today_success} tone="ok" />
        <Stat label="失败" value={data.today_failed} tone={data.today_failed ? 'err' : undefined} />
        <Stat label="成功率" value={rate} tone={data.success_rate >= 0.9 ? 'ok' : undefined} />
        <Stat label="执行中" value={data.running_count} />
      </div>

      <div className="card" style={{ padding: 20 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 14 }}>
          <Clock size={15} strokeWidth={1.8} color="var(--text-secondary)" />
          <span style={{ fontWeight: 500 }}>运行状态</span>
        </div>
        <div style={{ display: 'flex', gap: 24, flexWrap: 'wrap', fontSize: 13 }}>
          <span>最近执行：{fmt(data.last_run_at)}</span>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
            {data.worker_alive
              ? <><CheckCircle2 size={14} color="var(--success)" /> Worker 在线</>
              : <><AlertTriangle size={14} color="var(--danger)" /> Worker 离线</>}
          </span>
        </div>
        {data.last_error && (
          <div style={{ marginTop: 14, padding: '10px 12px', borderRadius: 8,
                        background: 'rgba(255,59,48,0.06)', color: '#c22a21', fontSize: 13 }}>
            最近失败原因：{data.last_error}
          </div>
        )}
      </div>

      <div className="card">
        <div style={{ padding: '16px 20px', borderBottom: '1px solid var(--border)',
                      fontWeight: 500 }}>最近任务</div>
        {data.recent_tasks.length === 0 ? (
          <div style={{ padding: 32, textAlign: 'center', color: 'var(--text-secondary)' }}>
            还没有任务记录
          </div>
        ) : (
          <div className="scroll-x">
            <table className="table">
              <thead><tr><th>时间</th><th>账号</th><th>状态</th><th>当前步骤</th><th></th></tr></thead>
              <tbody>
                {data.recent_tasks.map((t) => (
                  <tr key={t.task_uid}>
                    <td style={{ whiteSpace: 'nowrap', color: 'var(--text-secondary)' }}>
                      {new Date(t.created_at).toLocaleString('zh-CN')}
                    </td>
                    <td>{t.account_label}</td>
                    <td><StatusBadge status={t.status} /></td>
                    <td style={{ color: 'var(--text-secondary)' }}>{t.current_step || '—'}</td>
                    <td><Link className="btn btn-ghost btn-sm" to={`/tasks/${t.task_uid}`}>详情</Link></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}
