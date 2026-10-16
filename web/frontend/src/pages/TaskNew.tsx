import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Play, ShieldAlert } from 'lucide-react'
import { api, ApiError } from '../api/client'
import { useToast } from '../components/Toast'

/** 任务执行页：勾选一个或多个账号 → 设参数 → 确认 → 批量建任务。 */
export function TaskNew() {
  const [selected, setSelected] = useState<number[]>([])
  const [dryRun, setDryRun] = useState(false)
  const [timeoutSec, setTimeoutSec] = useState(180)
  const [maxRetries, setMaxRetries] = useState(0)
  const [confirming, setConfirming] = useState(false)
  const nav = useNavigate()
  const qc = useQueryClient()
  const toast = useToast()

  const { data: accounts = [] } = useQuery({ queryKey: ['accounts'], queryFn: api.accounts })
  const enabled = accounts.filter((a) => a.enabled)

  const toggle = (id: number) =>
    setSelected((prev) => prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id])
  const allOn = enabled.length > 0 && selected.length === enabled.length

  const create = useMutation({
    mutationFn: () => api.createTasksBatch({
      account_ids: selected, dry_run: dryRun,
      timeout_sec: timeoutSec, max_retries: maxRetries,
    }),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ['tasks'] })
      qc.invalidateQueries({ queryKey: ['dashboard'] })
      if (res.failed === 0) {
        toast('success', dryRun
          ? `演练任务已创建（${res.created} 个账号）`
          : `签到任务已创建（${res.created} 个账号）`)
        nav('/history')
      } else {
        // 部分失败：留在本页，把失败原因列出来
        const bad = res.items.filter((i) => !i.ok)
          .map((i) => `${i.account_label || i.account_id}：${i.message}`).join('；')
        toast('error', `成功 ${res.created} 个，失败 ${res.failed} 个 —— ${bad}`)
      }
    },
    onError: (e) => toast('error', e instanceof ApiError ? e.message : '创建失败'),
  })

  const chosen = enabled.filter((a) => selected.includes(a.id))

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 24, maxWidth: 720 }}>
      <h1 style={{ fontSize: 24, fontWeight: 600, margin: 0, letterSpacing: '-0.02em' }}>
        执行任务
      </h1>

      <div className="card" style={{ padding: 24, display: 'flex',
                                     flexDirection: 'column', gap: 20 }}>
        <div>
          <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between',
                        marginBottom: 8 }}>
            <label className="label" style={{ margin: 0 }}>
              账号{selected.length > 0 && `（已选 ${selected.length} 个）`}
            </label>
            {enabled.length > 0 && (
              <button type="button" className="btn btn-ghost"
                      style={{ fontSize: 12, padding: '2px 8px' }}
                      onClick={() => setSelected(allOn ? [] : enabled.map((a) => a.id))}>
                {allOn ? '清空' : '全选'}
              </button>
            )}
          </div>

          {enabled.length === 0 ? (
            <p style={{ fontSize: 13, color: 'var(--text-secondary)', margin: 0 }}>
              还没有可用账号，先去 <a href="/accounts" style={{ color: 'var(--accent)' }}>账号配置</a> 添加。
            </p>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 2,
                          border: '1px solid var(--border)', borderRadius: 10, padding: 4 }}>
              {enabled.map((a) => (
                <label key={a.id}
                       style={{ display: 'flex', alignItems: 'center', gap: 10,
                                padding: '9px 10px', borderRadius: 7, cursor: 'pointer',
                                background: selected.includes(a.id)
                                  ? 'var(--accent-soft, rgba(10,132,255,0.08))' : 'transparent' }}>
                  <input type="checkbox" checked={selected.includes(a.id)}
                         onChange={() => toggle(a.id)} />
                  <span style={{ flex: 1 }}>
                    <span style={{ fontWeight: 500 }}>{a.label}</span>
                    <span style={{ color: 'var(--text-secondary)', fontSize: 13, marginLeft: 8 }}>
                      {a.student_id_masked}
                    </span>
                  </span>
                  <span style={{ color: 'var(--text-secondary)', fontSize: 12 }}>
                    {a.fence_address || '未设围栏'}
                  </span>
                </label>
              ))}
            </div>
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

      {chosen.length > 0 && (
        <div className="card card-quiet" style={{ padding: 20, fontSize: 13 }}>
          <div style={{ fontWeight: 500, marginBottom: 10 }}>将执行 {chosen.length} 个账号</div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
            {chosen.map((a) => (
              <div key={a.id} style={{ display: 'grid',
                                       gridTemplateColumns: '110px 1fr 1fr', columnGap: 8 }}>
                <span style={{ fontWeight: 500 }}>{a.label}</span>
                <span style={{ color: 'var(--text-secondary)' }}>
                  {a.fence_address || '（未设围栏）'}
                </span>
                <span style={{ color: 'var(--text-secondary)' }}>{a.photo_path}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {!dryRun && chosen.length > 0 && (
        <div style={{ display: 'flex', gap: 10, padding: '12px 14px', borderRadius: 10,
                      background: 'rgba(255,159,10,0.08)', color: '#a86400', fontSize: 13 }}>
          <ShieldAlert size={16} style={{ flex: '0 0 auto', marginTop: 1 }} />
          <span>这是真实提交，会写入当天签到记录。同一天同一账号重复提交会被幂等拦截。</span>
        </div>
      )}

      <div style={{ display: 'flex', gap: 10 }}>
        <button className="btn btn-primary" disabled={selected.length === 0 || create.isPending}
                onClick={() => setConfirming(true)}>
          <Play size={15} />{' '}
          {create.isPending ? '创建中…'
            : `${dryRun ? '开始演练' : '开始签到'}${chosen.length > 1 ? `（${chosen.length} 个）` : ''}`}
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
              将对 <b>{chosen.length}</b> 个账号{dryRun ? '进行演练' : '执行签到'}：
              <span style={{ display: 'block', marginTop: 6 }}>
                {chosen.map((a) => a.label).join('、')}
              </span>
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
