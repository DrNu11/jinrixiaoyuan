import { useEffect, useRef, useState } from 'react'
import type { TaskEvent, TaskLog, TaskStatus } from '../api/types'

interface StreamState {
  status: TaskStatus | null
  step: string
  logs: TaskLog[]
  connected: boolean
  done: boolean
  errorMessage: string
  durationMs: number | null
  /** 待解验证码的目标名（如「苹果」）；空串表示当前没有待解验证码 */
  captchaTarget: string
}

const INITIAL: StreamState = {
  status: null, step: '', logs: [], connected: false, done: false,
  errorMessage: '', durationMs: null, captchaTarget: '',
}

/**
 * 订阅任务事件流（SSE）。
 * - 页面离开或 uid 变化时自动关闭连接
 * - 断线后按退避重连，最多 5 次
 * - 用 seq 去重，避免重连补发导致日志重复；旧任务事件不会覆盖新任务
 */
export function useTaskStream(taskUid: string | undefined) {
  const [state, setState] = useState<StreamState>(INITIAL)
  const seqRef = useRef(0)
  const esRef = useRef<EventSource | null>(null)
  const retryRef = useRef(0)
  const timerRef = useRef<number | null>(null)

  useEffect(() => {
    // 切换任务时重置全部流状态
    setState(INITIAL)
    seqRef.current = 0
    retryRef.current = 0

    if (!taskUid) return
    let closed = false

    const connect = () => {
      if (closed) return
      const es = new EventSource(`/api/v1/tasks/${taskUid}/events`)
      esRef.current = es

      es.onopen = () => {
        retryRef.current = 0
        setState((s) => ({ ...s, connected: true }))
      }

      es.onmessage = (ev) => {
        let payload: TaskEvent
        try { payload = JSON.parse(ev.data) } catch { return }

        if (payload.type === 'snapshot') {
          setState((s) => ({ ...s, status: payload.status, step: payload.step,
                             errorMessage: payload.error_message || s.errorMessage }))
          return
        }
        if (payload.type === 'status') {
          setState((s) => ({ ...s, status: payload.status, step: payload.step }))
          return
        }
        if (payload.type === 'captcha') {
          setState((s) => ({ ...s, step: payload.step, captchaTarget: payload.target }))
          return
        }
        if (payload.type === 'step') {
          setState((s) => ({ ...s, step: payload.step }))
          return
        }
        if (payload.type === 'log') {
          if (payload.seq <= seqRef.current) return      // 去重：忽略已处理的序号
          seqRef.current = payload.seq
          setState((s) => ({ ...s, logs: [...s.logs, {
            seq: payload.seq, level: payload.level, message: payload.message,
            created_at: new Date().toISOString(),
          }] }))
          return
        }
        if (payload.type === 'done') {
          setState((s) => ({ ...s, status: payload.status, done: true,
                             errorMessage: payload.error_message || '',
                             durationMs: payload.duration_ms ?? null,
                             captchaTarget: '' }))
          es.close()
        }
      }

      es.onerror = () => {
        es.close()
        setState((s) => ({ ...s, connected: false }))
        if (closed || retryRef.current >= 5) return
        const delay = Math.min(1000 * 2 ** retryRef.current, 15000)
        retryRef.current += 1
        timerRef.current = window.setTimeout(connect, delay)
      }
    }

    connect()
    return () => {
      closed = true
      if (timerRef.current) window.clearTimeout(timerRef.current)
      esRef.current?.close()
    }
  }, [taskUid])

  return state
}
