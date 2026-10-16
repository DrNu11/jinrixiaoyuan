import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Download, Search } from 'lucide-react'
import { api } from '../api/client'
import { StatusBadge, statusLabel } from '../components/StatusBadge'
import type { TaskStatus } from '../api/types'

const STATUSES: (TaskStatus | '')[] = ['', 'pending', 'running', 'success', 'failed', 'cancelled']

/** 任务历史：筛选 + 搜索 + 导出非敏感记录。 */
export function History() {
  const [status, setStatus] = useState<TaskStatus | ''>('')
  const [search, setSearch] = useState('')
  const [since, setSince] = useState('')
  const [until, setUntil] = useState('')
  const [page, setPage] = useState(1)

  const { data, isLoading } = useQuery({
    queryKey: ['tasks', status, search, since, until, page],
    queryFn: () => api.tasks({
      status: status || undefined, search: search || undefined,
      since: since || undefined, until: until || undefined,
      page, page_size: 20,
    }),
  })

  /** 导出当前页为 CSV。只含非敏感字段。 */
  const exportCsv = () => {
    const rows = data?.items ?? []
    const head = ['任务ID', '账号', '状态', '模式', '开始', '耗时(ms)', '错误']
    const body = rows.map((t) => [
      t.task_uid, t.account_label, statusLabel(t.status), t.dry_run ? '演练' : '提交',
      t.started_at ?? '', t.duration_ms ?? '', (t.error_message || '').replace(/[,\n]/g, ' '),
    ])
    const csv = [head, ...body].map((r) => r.join(',')).join('\n')
    const url = URL.createObjectURL(new Blob(['﻿' + csv], { type: 'text/csv;charset=utf-8' }))
    const a = document.createElement('a')
    a.href = url
    a.download = `tasks-${new Date().toISOString().slice(0, 10)}.csv`
    a.click()
    URL.revokeObjectURL(url)
  }

  const total = data?.total ?? 0
  const pages = Math.max(1, Math.ceil(total / 20))

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
        <h1 style={{ fontSize: 24, fontWeight: 600, margin: 0, letterSpacing: '-0.02em' }}>
          任务历史
        </h1>
        <div style={{ flex: 1 }} />
        <button className="btn btn-ghost" onClick={exportCsv} disabled={!data?.items.length}>
          <Download size={15} /> 导出 CSV
        </button>
      </div>

      <div className="card" style={{ padding: 16, display: 'flex', gap: 12, flexWrap: 'wrap' }}>
        <div style={{ flex: '1 1 220px', position: 'relative' }}>
          <Search size={14} style={{ position: 'absolute', left: 12, top: 12,
                                     color: 'var(--text-secondary)' }} />
          <input className="input" style={{ paddingLeft: 32 }} placeholder="搜索任务 ID / 错误信息"
                 value={search} onChange={(e) => { setSearch(e.target.value); setPage(1) }} />
        </div>
        <select className="select" style={{ flex: '0 1 150px' }} value={status}
                onChange={(e) => { setStatus(e.target.value as TaskStatus | ''); setPage(1) }}>
          {STATUSES.map((s) => (
            <option key={s} value={s}>{s === '' ? '全部状态' : statusLabel(s)}</option>
          ))}
        </select>
        <input className="input" type="date" style={{ flex: '0 1 160px' }} value={since}
               onChange={(e) => { setSince(e.target.value); setPage(1) }} />
        <input className="input" type="date" style={{ flex: '0 1 160px' }} value={until}
               onChange={(e) => { setUntil(e.target.value); setPage(1) }} />
      </div>

      <div className="card">
        {isLoading ? (
          <div style={{ padding: 32, color: 'var(--text-secondary)' }}>加载中…</div>
        ) : !data?.items.length ? (
          <div style={{ padding: 48, textAlign: 'center', color: 'var(--text-secondary)' }}>
            没有符合条件的记录
          </div>
        ) : (
          <div className="scroll-x">
            <table className="table">
              <thead><tr>
                <th>时间</th><th>账号</th><th>状态</th><th>模式</th>
                <th>耗时</th><th>错误</th><th></th>
              </tr></thead>
              <tbody>
                {data.items.map((t) => (
                  <tr key={t.task_uid}>
                    <td style={{ whiteSpace: 'nowrap', color: 'var(--text-secondary)' }}>
                      {new Date(t.created_at).toLocaleString('zh-CN')}
                    </td>
                    <td>{t.account_label}</td>
                    <td><StatusBadge status={t.status} /></td>
                    <td style={{ color: 'var(--text-secondary)' }}>{t.dry_run ? '演练' : '提交'}</td>
                    <td style={{ color: 'var(--text-secondary)' }}>
                      {t.duration_ms != null ? `${(t.duration_ms / 1000).toFixed(1)}s` : '—'}
                    </td>
                    <td style={{ color: 'var(--danger)', maxWidth: 240, overflow: 'hidden',
                                 textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {t.error_message || ''}
                    </td>
                    <td><Link className="btn btn-ghost btn-sm" to={`/tasks/${t.task_uid}`}>详情</Link></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {pages > 1 && (
        <div style={{ display: 'flex', gap: 10, alignItems: 'center', justifyContent: 'center' }}>
          <button className="btn btn-ghost btn-sm" disabled={page <= 1}
                  onClick={() => setPage((p) => p - 1)}>上一页</button>
          <span style={{ fontSize: 13, color: 'var(--text-secondary)' }}>
            {page} / {pages}（共 {total} 条）
          </span>
          <button className="btn btn-ghost btn-sm" disabled={page >= pages}
                  onClick={() => setPage((p) => p + 1)}>下一页</button>
        </div>
      )}
    </div>
  )
}
