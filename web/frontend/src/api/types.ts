/** 与后端 DTO 对齐的类型定义。凭据字段一律不存在于任何响应中。 */

export type TaskStatus = 'pending' | 'running' | 'success' | 'failed' | 'cancelled'

export interface Me {
  username: string
  created_at: string | null
  last_login_at: string | null
}

export interface Account {
  id: number
  label: string
  student_id_masked: string
  tenant_id: string
  fence_address: string
  longitude: string
  latitude: string
  device_id: string
  device_id_tail: string
  photo_path: string
  enabled: boolean
  has_password: boolean
  created_at: string
  updated_at: string
}

export interface AccountCreate {
  label: string
  student_id: string
  password: string
  tenant_id?: string
  fence_address?: string
  longitude?: string
  latitude?: string
  device_id?: string
  photo_path?: string
  enabled?: boolean
}

export interface Task {
  id: number
  task_uid: string
  account_id: number
  account_label: string
  task_type: string
  status: TaskStatus
  dry_run: boolean
  current_step: string
  params_summary: Record<string, unknown>
  timeout_sec: number
  max_retries: number
  retry_count: number
  retry_of: string | null
  started_at: string | null
  finished_at: string | null
  duration_ms: number | null
  error_code: string
  error_message: string
  created_at: string
}

export interface TaskLog {
  seq: number
  level: 'info' | 'warn' | 'error'
  message: string
  created_at: string
}

export interface TaskDetail extends Task {
  logs: TaskLog[]
}

export interface TaskList {
  items: Task[]
  total: number
  page: number
  page_size: number
}

/** 批量创建的单条结果。ok=false 时 task_uid 为空，message 说明原因。 */
export interface TaskBatchItem {
  account_id: number
  account_label: string
  ok: boolean
  task_uid: string
  message: string
}

export interface TaskBatchResult {
  items: TaskBatchItem[]
  created: number
  failed: number
}

export interface Dashboard {
  worker_alive: boolean
  db_ok: boolean
  redis_ok: boolean
  today_total: number
  today_success: number
  today_failed: number
  success_rate: number
  last_run_at: string | null
  running_count: number
  last_error: string
  recent_tasks: Task[]
}

export interface AppSettings {
  default_timeout: number
  default_retries: number
  log_retention_days: number
  max_task_log_bytes: number
  production: boolean
}

/** SSE 事件：后端推来的三种载荷 */
export type TaskEvent =
  | { type: 'snapshot'; status: TaskStatus; step: string; error_code: string; error_message: string }
  | { type: 'status'; status: TaskStatus; step: string; ts: string }
  | { type: 'step'; step: string }
  | { type: 'captcha'; target: string; step: string }
  | { type: 'log'; seq: number; level: 'info' | 'warn' | 'error'; message: string }
  | { type: 'done'; status: TaskStatus; ok: boolean; error_code: string; error_message: string; duration_ms: number; ts: string }
