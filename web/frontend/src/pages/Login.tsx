import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { Activity, LogIn } from 'lucide-react'
import { api, ApiError } from '../api/client'

/** 管理员登录页。凭据只提交一次，绝不写入 localStorage。 */
export function Login() {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const nav = useNavigate()
  const qc = useQueryClient()

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setBusy(true)
    try {
      await api.login(username, password)
      setPassword('')                       // 成功后立刻清空内存中的密码
      await qc.invalidateQueries({ queryKey: ['me'] })
      nav('/', { replace: true })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : '登录失败，请重试')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div style={{ minHeight: '100%', display: 'flex', alignItems: 'center',
                  justifyContent: 'center', padding: 24 }}>
      <form onSubmit={submit} className="card"
            style={{ width: '100%', maxWidth: 380, padding: 32 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 6 }}>
          <Activity size={20} strokeWidth={2} color="var(--accent)" />
          <h1 style={{ fontSize: 20, fontWeight: 600, margin: 0 }}>签到控制台</h1>
        </div>
        <p style={{ color: 'var(--text-secondary)', margin: '0 0 24px', fontSize: 13 }}>
          仅限管理员访问
        </p>

        <label className="label" htmlFor="u">用户名</label>
        <input id="u" className="input" value={username} autoComplete="username"
               onChange={(e) => setUsername(e.target.value)} required autoFocus />

        <label className="label" htmlFor="p" style={{ marginTop: 16 }}>密码</label>
        <input id="p" className="input" type="password" value={password}
               autoComplete="current-password"
               onChange={(e) => setPassword(e.target.value)} required />

        {error && (
          <div role="alert" style={{ marginTop: 14, padding: '9px 12px', borderRadius: 8,
                                     background: 'rgba(255,59,48,0.08)',
                                     color: 'var(--danger)', fontSize: 13 }}>{error}</div>
        )}

        <button className="btn btn-primary" type="submit" disabled={busy}
                style={{ width: '100%', marginTop: 24 }}>
          <LogIn size={15} /> {busy ? '登录中…' : '登录'}
        </button>
      </form>
    </div>
  )
}
