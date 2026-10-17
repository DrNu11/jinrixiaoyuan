/** API 客户端：统一 CSRF、统一错误、绝不缓存凭据。 */

export class ApiError extends Error {
  code: string
  status: number
  constructor(message: string, code = 'unknown', status = 0) {
    super(message)
    this.code = code
    this.status = status
  }
}

/** 读取 CSRF 令牌。令牌非 HttpOnly，由后端下发，只放内存 + Cookie。 */
function csrf(): string {
  const m = document.cookie.match(/(?:^|;\s*)cpd_csrf=([^;]+)/)
  return m ? decodeURIComponent(m[1]) : ''
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method ?? 'GET').toUpperCase()
  const headers: Record<string, string> = { ...(init.headers as Record<string, string>) }
  if (init.body && !headers['Content-Type']) headers['Content-Type'] = 'application/json'
  if (!['GET', 'HEAD', 'OPTIONS'].includes(method)) headers['X-CSRF-Token'] = csrf()

  const res = await fetch(path, { ...init, method, headers, credentials: 'same-origin' })

  if (res.status === 204) return undefined as T

  const text = await res.text()
  let data: unknown = null
  try { data = text ? JSON.parse(text) : null } catch { /* 非 JSON 响应 */ }

  if (!res.ok) {
    const err = (data as { error?: { code?: string; message?: string } } | null)?.error
    throw new ApiError(err?.message || `请求失败（${res.status}）`, err?.code || 'http_error', res.status)
  }
  return data as T
}

export const api = {
  // ---- 认证
  login: (username: string, password: string) =>
    request<import('./types').Me>('/api/v1/auth/login', {
      method: 'POST', body: JSON.stringify({ username, password }),
    }),
  logout: () => request<{ ok: boolean }>('/api/v1/auth/logout', { method: 'POST' }),
  me: () => request<import('./types').Me>('/api/v1/auth/me'),

  // ---- 仪表盘
  dashboard: () => request<import('./types').Dashboard>('/api/v1/dashboard/summary'),

  // ---- 账号
  accounts: () => request<import('./types').Account[]>('/api/v1/accounts'),
  createAccount: (body: import('./types').AccountCreate) =>
    request<import('./types').Account>('/api/v1/accounts', { method: 'POST', body: JSON.stringify(body) }),
  updateAccount: (id: number, body: Partial<import('./types').AccountCreate>) =>
    request<import('./types').Account>(`/api/v1/accounts/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  deleteAccount: (id: number) =>
    request<{ ok: boolean }>(`/api/v1/accounts/${id}`, { method: 'DELETE' }),
  /** 上传打卡照片：直接传二进制，返回相对仓库根的路径 */
  uploadPhoto: async (blob: Blob): Promise<{ path: string; bytes: number }> => {
    const fd = new FormData()
    const ext = blob.type === 'image/png' ? 'png' : blob.type === 'image/webp' ? 'webp' : 'jpg'
    fd.append('file', blob, `photo.${ext}`)
    const res = await fetch('/api/v1/accounts/photo', {
      method: 'POST', body: fd, credentials: 'same-origin',
      headers: { 'X-CSRF-Token': csrf() },   // 不设 Content-Type，交给浏览器带 boundary
    })
    const text = await res.text()
    const data = text ? JSON.parse(text) : null
    if (!res.ok) {
      throw new ApiError(data?.error?.message || `上传失败（${res.status}）`,
                         data?.error?.code || 'upload_failed', res.status)
    }
    return data
  },
  testAccount: (id: number) =>
    request<{ ok: boolean; message: string }>(`/api/v1/accounts/${id}/test`, { method: 'POST' }),

  // ---- 任务
  tasks: (params: Record<string, string | number | undefined> = {}) => {
    const q = new URLSearchParams()
    Object.entries(params).forEach(([k, v]) => { if (v !== undefined && v !== '') q.set(k, String(v)) })
    const qs = q.toString()
    return request<import('./types').TaskList>(`/api/v1/tasks${qs ? `?${qs}` : ''}`)
  },
  task: (uid: string) => request<import('./types').TaskDetail>(`/api/v1/tasks/${uid}`),
  createTask: (body: { account_id: number; dry_run?: boolean; timeout_sec?: number; max_retries?: number }) =>
    request<import('./types').Task>('/api/v1/tasks', { method: 'POST', body: JSON.stringify(body) }),
  /** 批量创建：给多个账号各建一条任务，逐账号独立成败 */
  createTasksBatch: (body: { account_ids: number[]; dry_run?: boolean; timeout_sec?: number; max_retries?: number }) =>
    request<import('./types').TaskBatchResult>('/api/v1/tasks/batch',
      { method: 'POST', body: JSON.stringify(body) }),
  cancelTask: (uid: string) =>
    request<{ ok: boolean; message: string }>(`/api/v1/tasks/${uid}/cancel`, { method: 'POST' }),
  retryTask: (uid: string) =>
    request<import('./types').Task>(`/api/v1/tasks/${uid}/retry`, { method: 'POST' }),
  /** 提交验证码格子号（如 "1 3 4"）。空串表示放弃。 */
  submitCaptcha: (uid: string, tiles: string) =>
    request<{ ok: boolean; message: string }>(`/api/v1/tasks/${uid}/captcha`,
      { method: 'POST', body: JSON.stringify({ tiles }) }),

  // ---- 设置
  settings: () => request<import('./types').AppSettings>('/api/v1/settings'),
  updateSettings: (body: Partial<import('./types').AppSettings>) =>
    request<import('./types').AppSettings>('/api/v1/settings', { method: 'PATCH', body: JSON.stringify(body) }),
}
