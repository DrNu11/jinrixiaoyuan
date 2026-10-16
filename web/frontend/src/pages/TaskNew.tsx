import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Play, ShieldAlert } from 'lucide-react'
import { api, ApiError } from '../api/client'
import { useToast } from '../components/Toast'

/** 任务执行页：选账号 → 设参数 → 确认 → 跳详情看实时日志。 */
export function TaskNew() {
  const [accountId, setAccountId] = useState<number | ''>('')
  const [dryRun, setDryRun] = useState(false)
  const [timeoutSec, setTimeoutSec] = useState(180)
  const [maxRetries, setMaxRetries] = useState(0)
  const [confirming, setConfirming] = useState(false)
  const nav = useNavigate()
  const qc = useQueryClient()
  const toast = useToast()

  const { data: accounts = [] } = useQuery({ queryKey: ['accounts'], queryFn: api.accounts })

  const create = useMutation({
    mutationFn: () => api.createTask({
      account_id: Number(accountId), dry_run: dryRun,
      timeout_sec: timeoutSec, max_retries: maxRetries,
    }),
    onSuccess: (task) => {
      qc.invalidateQueries({ queryKey: ['tasks'] })
      qc.invalidateQueries({ queryKey: ['dashboard'] })
      toast('success', dryRun ? '演练任务已创建' : '任务已创建')
      nav(`/tasks/${task.task_uid}`)
    },
    onError: (e) => toast('error', e instanceof ApiError ? e.message : '创建失败'),
  })

  const enabled = accounts.filter((a) => a.enabled)
  const selected = enabled.find((a) => a.id === Number(accountId))

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 24, maxWidth: 720 }}>
      <h1 style={{ fontSize: 24, fontWeight: 600, margin: 0, letterSpacing: '-0.02em' }}>
        执行任务
      </h1>

      <div className="card" style={{ padding: 24, display: 'flex',
                                     flexDirection: 'column', gap: 20 }}>
        <div>
          <label className="label" htmlFor="acc">账号</label>
          <select id="acc" className="select" value={accountId}
                  onChange={(e) => setAccountId(e.target.value ? Number(e.target.value) : '')}>
            <option value="">请选择账号…</option>
            {enabled.map((a) => (
              <option key={a.id} value={a.id}>
                {a.label}（{a.student_id_masked}）
              </option>
            ))}
          </select>
          {enabled.length === 0 && (
            <p style={{ fontSize: 13, color: 'var(--text-secondary)', marginTop: 8 }}>
              还没有可用账号，先去 <a href="/accounts" style={{ color: 'var(--accent)' }}>账号配置</a> 添加。
            </p>
          )}
        </div>

        <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap' }}>
          <div style={{ flex: '1 1 200px' }}>
            <label className="label" htmlFor="to">超时（秒）</label>
            <input id="to" className="input" type="number" min={10} max={1800}
                   value={timeoutSec} onChange={(e) => setTimeoutSec(Number(e.target.value))} />
          </div>
          <div style={{ flex: '1 1 200px' }}>
            <label className="label" htmlFor="rt">失败自动重试</label>
            <select id="rt" className="select" value={maxRetries}
                    onChange={(e) => setMaxRetries(Number(e.target.value))}>
              {[0, 1, 2, 3].map((n) => <option key={n} value={n}>{n} 次</option>)}
            </select>
          </div>
        </div>

        <label style={{ display: 'flex', alignItems: 'flex-start', gap: 10, cursor: 'pointer' }}>
          <input type="checkbox" checked={dryRun} style={{ marginTop: 3 }}
                 onChange={(e) => setDryRun(e.target.checked)} />
          <span>
            <span style={{ fontWeight: 500 }}>演练模式（dry-run）</span>
            <span style={{ display: 'block', fontSize: 13, color: 'var(--text-secondary)' }}>
              只跑到提交前，不真正签到。建议首次先演练一次。
            </span>
          </span>
        </label>
      </div>

      {selected && (
        <div className="card card-quiet" style={{ padding: 20, fontSize: 13 }}>
          <div style={{ fontWeight: 500, marginBottom: 10 }}>将使用以下配置</div>
          <div style={{ display: 'grid', gridTemplateColumns: '110px 1fr', rowGap: 6 }}>
            <span style={{ color: 'var(--text-secondary)' }}>账号</span><span>{selected.label}</span>
            <span style={{ color: 'var(--text-secondary)' }}>围栏</span>
            <span>{selected.fence_address || '（未设置）'}</span>
            <span style={{ color: 'var(--text-secondary)' }}>设备</span>
            <span>…{selected.device_id_tail || '未设置'}</span>
            <span style={{ color: 'var(--text-secondary)' }}>照片</span>
            <span>{selected.photo_path}</span>
          </div>
        </div>
      )}

      {!dryRun && (
        <div style={{ display: 'flex', gap: 10, padding: '12px 14px', borderRadius: 10,
                      background: 'rgba(255,159,10,0.08)', color: '#a86400', fontSize: 13 }}>
          <ShieldAlert size={16} style={{ flex: '0 0 auto', marginTop: 1 }} />
          <span>这是真实提交，会写入当天签到记录。同一天同一账号重复提交会被幂等拦截。</span>
        </div>
      )}

      <div style={{ display: 'flex', gap: 10 }}>
        <button className="btn btn-primary" disabled={!accountId || create.isPending}
                onClick={() => setConfirming(true)}>
          <Play size={15} /> {create.isPending ? '创建中…' : dryRun ? '开始演练' : '开始签到'}
        </button>
      </div>

      {confirming && (
        <div style={{ position: 'fixed', inset: 0, zIndex: 60, display: 'flex',
                      alignItems: 'center', justifyContent: 'center', padding: 24 }}
             role="dialog" aria-modal="true">
          <div style={{ position: 'absolute', inset: 0, background: 'rgba(0,0,0,0.25)' }}
               onClick={() => setConfirming(false)} />
          <div className="card" style={{ position: 'relative', width: '100%', maxWidth: 400,
                                         padding: 24, boxShadow: 'var(--shadow-2)' }}>
            <div style={{ fontWeight: 600, fontSize: 16, marginBottom: 8 }}>确认执行</div>
            <p style={{ color: 'var(--text-secondary)', fontSize: 13, marginTop: 0 }}>
              将以 <b>{selected?.label}</b> 的身份{dryRun ? '进行演练' : '执行签到'}。
            </p>
            <div style={{ display: 'flex', gap: 10, justifyContent: 'flex-end', marginTop: 20 }}>
              <button className="btn btn-ghost" onClick={() => setConfirming(false)}>取消</button>
              <button className="btn btn-primary" onClick={() => { setConfirming(false); create.mutate() }}>
                确认
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
