import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Save } from 'lucide-react'
import { api, ApiError } from '../api/client'
import { useToast } from '../components/Toast'

/** 系统设置：默认超时/重试/日志保留 + 依赖状态。 */
export function SettingsPage() {
  const qc = useQueryClient()
  const toast = useToast()
  const { data } = useQuery({ queryKey: ['settings'], queryFn: api.settings })
  const { data: dash } = useQuery({
    queryKey: ['dashboard'], queryFn: api.dashboard, refetchInterval: 15000,
  })

  const [timeout, setTimeoutSec] = useState(180)
  const [retries, setRetries] = useState(0)
  const [retention, setRetention] = useState(14)

  useEffect(() => {
    if (!data) return
    setTimeoutSec(data.default_timeout)
    setRetries(data.default_retries)
    setRetention(data.log_retention_days)
  }, [data])

  const save = useMutation({
    mutationFn: () => api.updateSettings({
      default_timeout: timeout, default_retries: retries, log_retention_days: retention,
    }),
    onSuccess: () => {
      toast('success', '已保存')
      qc.invalidateQueries({ queryKey: ['settings'] })
    },
    onError: (e) => toast('error', e instanceof ApiError ? e.message : '保存失败'),
  })

  const Row = ({ label, ok }: { label: string; ok?: boolean }) => (
    <div style={{ display: 'flex', justifyContent: 'space-between', padding: '10px 0',
                  borderBottom: '1px solid var(--border)', fontSize: 13 }}>
      <span style={{ color: 'var(--text-secondary)' }}>{label}</span>
      <span style={{ color: ok ? 'var(--success)' : 'var(--danger)', fontWeight: 500 }}>
        {ok ? '正常' : '异常'}
      </span>
    </div>
  )

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 24, maxWidth: 640 }}>
      <h1 style={{ fontSize: 24, fontWeight: 600, margin: 0, letterSpacing: '-0.02em' }}>
        系统设置
      </h1>

      <div className="card" style={{ padding: 24, display: 'grid', gap: 18 }}>
        <div style={{ fontWeight: 500 }}>任务默认值</div>
        <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap' }}>
          <div style={{ flex: '1 1 160px' }}>
            <label className="label">默认超时（秒）</label>
            <input className="input" type="number" min={10} max={1800} value={timeout}
                   onChange={(e) => setTimeoutSec(Number(e.target.value))} />
          </div>
          <div style={{ flex: '1 1 160px' }}>
            <label className="label">默认重试次数</label>
            <select className="select" value={retries}
                    onChange={(e) => setRetries(Number(e.target.value))}>
              {[0, 1, 2, 3].map((n) => <option key={n} value={n}>{n}</option>)}
            </select>
          </div>
          <div style={{ flex: '1 1 160px' }}>
            <label className="label">日志保留（天）</label>
            <input className="input" type="number" min={1} max={365} value={retention}
                   onChange={(e) => setRetention(Number(e.target.value))} />
          </div>
        </div>
        <div>
          <button className="btn btn-primary" onClick={() => save.mutate()} disabled={save.isPending}>
            <Save size={15} /> {save.isPending ? '保存中…' : '保存设置'}
          </button>
        </div>
      </div>

      <div className="card" style={{ padding: 24 }}>
        <div style={{ fontWeight: 500, marginBottom: 8 }}>运行状态</div>
        <Row label="数据库" ok={dash?.db_ok} />
        <Row label="Redis" ok={dash?.redis_ok} />
        <Row label="Worker" ok={dash?.worker_alive} />
        <div style={{ marginTop: 16, fontSize: 12, color: 'var(--text-secondary)' }}>
          运行模式：{data?.production ? '生产' : '开发'}　
          单任务日志上限：{((data?.max_task_log_bytes ?? 0) / 1024 / 1024).toFixed(0)} MB
        </div>
      </div>
    </div>
  )
}
