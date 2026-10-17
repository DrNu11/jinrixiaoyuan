import { useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ClipboardPaste, ImageUp, Pencil, Play, Plug, Plus, Trash2, Wand2 } from 'lucide-react'
import { api, ApiError } from '../api/client'
import { useToast } from '../components/Toast'
import type { Account, AccountCreate } from '../api/types'

const EMPTY: AccountCreate = {
  label: '', student_id: '', password: '', tenant_id: '',
  fence_address: '', longitude: '', latitude: '', device_id: '',
  photo_path: 'myphoto.jpg', enabled: true,
}

/** 上次用过的非敏感配置：存本地，下次开表单自动带出。不含任何凭据。 */
const LAST_KEY = 'cpd.lastAccountConfig'
type LastConfig = Pick<AccountCreate,
  'tenant_id' | 'fence_address' | 'longitude' | 'latitude' | 'device_id' | 'photo_path'>

function loadLocalLast(): Partial<LastConfig> {
  try { return JSON.parse(localStorage.getItem(LAST_KEY) || '{}') } catch { return {} }
}

/** 从最近一个已有账号取配置，作为本地缓存为空时的回落 */
function fromAccount(a: Account): LastConfig {
  return {
    tenant_id: a.tenant_id, fence_address: a.fence_address,
    longitude: a.longitude, latitude: a.latitude,
    device_id: a.device_id,
    photo_path: a.photo_path,
  }
}
function saveLast(c: LastConfig) {
  try { localStorage.setItem(LAST_KEY, JSON.stringify(c)) } catch { /* 隐私模式忽略 */ }
}

export function Accounts() {
  const [editing, setEditing] = useState<Account | null>(null)
  const [form, setForm] = useState<AccountCreate>(EMPTY)
  const [open, setOpen] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [dragging, setDragging] = useState(false)
  const fileRef = useRef<HTMLInputElement>(null)
  const nav = useNavigate()
  const qc = useQueryClient()
  const toast = useToast()

  const { data: rows = [], isLoading } = useQuery({ queryKey: ['accounts'], queryFn: api.accounts })

  const set = <K extends keyof AccountCreate>(k: K, v: AccountCreate[K]) =>
    setForm((f) => ({ ...f, [k]: v }))

  /** 取「上次配置」：优先本地缓存，为空则回落到最近一个已有账号 */
  const lastConfig = (): Partial<LastConfig> => {
    const local = loadLocalLast()
    if (Object.keys(local).length) return local
    const newest = rows[rows.length - 1]     // 列表按 id 升序，最后一条最新
    return newest ? fromAccount(newest) : {}
  }

  /** 打开新增表单时，自动带出上次的配置（不含学号/密码） */
  const openNew = () => {
    setEditing(null)
    setForm({ ...EMPTY, ...lastConfig() })
    setOpen(true)
  }

  /** 手动沿用：用上次配置覆盖当前表单 */
  const applyLast = () => {
    const last = lastConfig()
    if (!Object.keys(last).length) { toast('info', '还没有可沿用的配置'); return }
    setForm((f) => ({ ...f, ...last }))
    toast('success', '已沿用上次配置')
  }

  /** 上传图片：粘贴 / 拖拽 / 选择文件 三条路都汇到这里 */
  const uploadImage = async (blob: Blob) => {
    if (!blob.type.startsWith('image/')) { toast('error', '只支持图片'); return }
    setUploading(true)
    try {
      const r = await api.uploadPhoto(blob)
      set('photo_path', r.path)
      toast('success', `照片已保存（${(r.bytes / 1024).toFixed(0)} KB）`)
    } catch (e) {
      toast('error', e instanceof ApiError ? e.message : '上传失败')
    } finally {
      setUploading(false)
    }
  }

  /** 在照片输入框里按 Cmd/Ctrl+V 直接粘图 */
  const onPaste = (e: React.ClipboardEvent) => {
    const item = Array.from(e.clipboardData.items).find((i) => i.type.startsWith('image/'))
    if (!item) return
    const blob = item.getAsFile()
    if (blob) { e.preventDefault(); void uploadImage(blob) }
  }

  const save = useMutation({
    mutationFn: async () => {
      if (editing) {
        const patch: Partial<AccountCreate> = { ...form }
        if (!patch.password) delete patch.password
        return api.updateAccount(editing.id, patch)
      }
      return api.createAccount(form)
    },
    onSuccess: () => {
      saveLast({                                   // 记住本次非敏感配置
        tenant_id: form.tenant_id, fence_address: form.fence_address,
        longitude: form.longitude, latitude: form.latitude,
        device_id: form.device_id, photo_path: form.photo_path,
      })
      toast('success', editing ? '已保存' : '已添加')
      setOpen(false); setEditing(null); setForm(EMPTY)
      qc.invalidateQueries({ queryKey: ['accounts'] })
    },
    onError: (e) => toast('error', e instanceof ApiError ? e.message : '保存失败'),
  })

  const remove = useMutation({
    mutationFn: (id: number) => api.deleteAccount(id),
    onSuccess: () => { toast('info', '已删除'); qc.invalidateQueries({ queryKey: ['accounts'] }) },
  })
  const test = useMutation({
    mutationFn: (id: number) => api.testAccount(id),
    onSuccess: (r) => toast(r.ok ? 'success' : 'error', r.message),
    onError: (e) => toast('error', e instanceof ApiError ? e.message : '测试失败'),
  })

  /** 立即给该账号签到：建任务 → 跳详情看实时日志。同一天重复点会被幂等拦截。 */
  const signNow = useMutation({
    mutationFn: (id: number) => api.createTask({ account_id: id }),
    onSuccess: (task, id) => {
      qc.invalidateQueries({ queryKey: ['tasks'] })
      qc.invalidateQueries({ queryKey: ['dashboard'] })
      const label = rows.find((r) => r.id === id)?.label ?? ''
      toast('success', `「${label}」签到任务已创建`)
      nav(`/tasks/${task.task_uid}`)
    },
    onError: (e) => toast('error', e instanceof ApiError ? e.message : '签到失败'),
  })

  const startEdit = (a: Account) => {
    setEditing(a)
    setForm({ ...EMPTY, label: a.label, tenant_id: a.tenant_id,
              fence_address: a.fence_address, longitude: a.longitude, latitude: a.latitude,
              photo_path: a.photo_path, enabled: a.enabled, student_id: '', password: '' })
    setOpen(true)
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
        <h1 style={{ fontSize: 24, fontWeight: 600, margin: 0, letterSpacing: '-0.02em' }}>
          账号配置
        </h1>
        <div style={{ flex: 1 }} />
        <button className="btn btn-primary" onClick={openNew}><Plus size={15} /> 添加账号</button>
      </div>

      <div className="card">
        {isLoading ? (
          <div style={{ padding: 32, color: 'var(--text-secondary)' }}>加载中…</div>
        ) : rows.length === 0 ? (
          <div style={{ padding: 40, textAlign: 'center', color: 'var(--text-secondary)' }}>
            还没有账号，点右上角添加。
          </div>
        ) : (
          <div className="scroll-x">
            <table className="table">
              <thead><tr>
                <th>别名</th><th>学号</th><th>围栏</th><th>设备</th><th>状态</th><th></th>
              </tr></thead>
              <tbody>
                {rows.map((a) => (
                  <tr key={a.id}>
                    <td style={{ fontWeight: 500 }}>{a.label}</td>
                    <td>{a.student_id_masked}</td>
                    <td style={{ color: 'var(--text-secondary)' }}>{a.fence_address || '—'}</td>
                    <td style={{ color: 'var(--text-secondary)' }}>…{a.device_id_tail || '—'}</td>
                    <td>
                      <span className={`badge badge-${a.enabled ? 'success' : 'cancelled'}`}>
                        <span className="badge-dot" />{a.enabled ? '启用' : '停用'}
                      </span>
                    </td>
                    <td style={{ whiteSpace: 'nowrap' }}>
                      <button className="btn btn-primary btn-sm" title="立即签到"
                              style={{ marginRight: 6 }}
                              onClick={() => signNow.mutate(a.id)}
                              disabled={!a.enabled || signNow.isPending}>
                        <Play size={13} />
                        {signNow.isPending && signNow.variables === a.id ? '签到中…' : '立即签到'}
                      </button>
                      <button className="btn btn-ghost btn-sm" title="连接测试"
                              onClick={() => test.mutate(a.id)} disabled={test.isPending}>
                        <Plug size={13} />
                      </button>
                      <button className="btn btn-ghost btn-sm" title="编辑"
                              onClick={() => startEdit(a)}><Pencil size={13} /></button>
                      <button className="btn btn-danger btn-sm" title="删除"
                              onClick={() => confirm(`确定删除「${a.label}」？`) && remove.mutate(a.id)}>
                        <Trash2 size={13} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {open && (
        <div style={{ position: 'fixed', inset: 0, zIndex: 60, display: 'flex',
                      alignItems: 'center', justifyContent: 'center', padding: 24 }}
             role="dialog" aria-modal="true">
          <div style={{ position: 'absolute', inset: 0, background: 'rgba(0,0,0,0.25)' }}
               onClick={() => setOpen(false)} />
          <div className="card" style={{ position: 'relative', width: '100%', maxWidth: 600,
                                         padding: 24, maxHeight: '88vh', overflowY: 'auto',
                                         boxShadow: 'var(--shadow-2)' }}>
            <div style={{ display: 'flex', alignItems: 'center', marginBottom: 20 }}>
              <span style={{ fontWeight: 600, fontSize: 16 }}>
                {editing ? '编辑账号' : '添加账号'}
              </span>
              <div style={{ flex: 1 }} />
              {!editing && (
                <button className="btn btn-ghost btn-sm" onClick={applyLast} title="沿用上次的围栏/坐标/设备/照片">
                  <Wand2 size={13} /> 沿用上次
                </button>
              )}
            </div>

            <div style={{ display: 'grid', gap: 14 }}>
              <div>
                <label className="label">别名</label>
                <input className="input" value={form.label}
                       onChange={(e) => set('label', e.target.value)} placeholder="例如：我的账号" />
              </div>
              {!editing && (
                <div>
                  <label className="label">学号</label>
                  <input className="input" value={form.student_id} autoComplete="off"
                         onChange={(e) => set('student_id', e.target.value)} />
                </div>
              )}
              <div>
                <label className="label">{editing ? '新密码（留空表示不修改）' : '密码'}</label>
                <input className="input" type="password" value={form.password}
                       autoComplete="new-password" placeholder={editing ? '••••••' : ''}
                       onChange={(e) => set('password', e.target.value)} />
              </div>

              {/* 照片：粘贴 / 拖拽 / 选择文件 */}
              <div>
                <label className="label">打卡照片</label>
                <div onPaste={onPaste} onDragOver={(e) => { e.preventDefault(); setDragging(true) }}
                     onDragLeave={() => setDragging(false)}
                     onDrop={(e) => {
                       e.preventDefault(); setDragging(false)
                       const f = e.dataTransfer.files[0]
                       if (f) void uploadImage(f)
                     }}
                     style={{ display: 'flex', gap: 8, alignItems: 'center',
                              padding: 8, borderRadius: 8, border: '1px dashed',
                              borderColor: dragging ? 'var(--accent)' : 'var(--border-strong)',
                              background: dragging ? 'var(--accent-soft)' : 'transparent',
                              transition: 'border-color 200ms, background 200ms' }}>
                  <input className="input" style={{ flex: 1 }} value={form.photo_path}
                         placeholder="点这里后按 ⌘V 粘图，或拖拽图片进来"
                         onChange={(e) => set('photo_path', e.target.value)} />
                  <button type="button" className="btn btn-ghost btn-sm"
                          onClick={() => fileRef.current?.click()} disabled={uploading}>
                    <ImageUp size={14} /> {uploading ? '上传中…' : '选文件'}
                  </button>
                  <input ref={fileRef} type="file" accept="image/*" hidden
                         onChange={(e) => {
                           const f = e.target.files?.[0]
                           if (f) void uploadImage(f)
                           e.target.value = ''
                         }} />
                </div>
                <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 6,
                              display: 'flex', alignItems: 'center', gap: 5 }}>
                  <ClipboardPaste size={12} />
                  支持 ⌘V / Ctrl+V 粘贴剪贴板图片、拖拽文件，或点「选文件」。上传后自动填路径。
                </div>
              </div>

              <div>
                <label className="label">围栏地址</label>
                <input className="input" value={form.fence_address}
                       onChange={(e) => set('fence_address', e.target.value)} />
              </div>
              <div>
                <label className="label">租户 ID</label>
                <input className="input" value={form.tenant_id}
                       onChange={(e) => set('tenant_id', e.target.value)} />
              </div>
              <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap' }}>
                <div style={{ flex: '1 1 160px' }}>
                  <label className="label">经度</label>
                  <input className="input" value={form.longitude}
                         onChange={(e) => set('longitude', e.target.value)} />
                </div>
                <div style={{ flex: '1 1 160px' }}>
                  <label className="label">纬度</label>
                  <input className="input" value={form.latitude}
                         onChange={(e) => set('latitude', e.target.value)} />
                </div>
              </div>
              <div>
                <label className="label">
                  设备 ID{editing && '（留空表示不修改；须与真机一致）'}
                </label>
                <input className="input" value={form.device_id} autoComplete="off"
                       onChange={(e) => set('device_id', e.target.value)} />
              </div>
              <label style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
                <input type="checkbox" checked={form.enabled}
                       onChange={(e) => set('enabled', e.target.checked)} />
                启用该账号
              </label>
            </div>

            <div style={{ display: 'flex', gap: 10, justifyContent: 'flex-end', marginTop: 24 }}>
              <button className="btn btn-ghost" onClick={() => setOpen(false)}>取消</button>
              <button className="btn btn-primary" onClick={() => save.mutate()}
                      disabled={save.isPending || !form.label}>
                {save.isPending ? '保存中…' : '保存'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
