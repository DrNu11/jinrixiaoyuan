import type { TaskStatus } from '../api/types'

/** 状态在轨道上的推进阶段：等待 0 → 执行 1 → 终态 2 */
const PHASE: Record<TaskStatus, number> = {
  pending: 0, running: 1, success: 2, failed: 2, cancelled: 2,
}

const NODES = 3

interface Props {
  status: TaskStatus
  step?: string
  /** 可选：错误码，失败时展示在节点下方 */
  errorMessage?: string
}

/**
 * 任务状态脉冲轨道 —— 本项目的视觉记忆点。
 * 细线 + 节点表示 等待 → 执行 → 成功/失败 的推进；执行中节点做低噪声呼吸。
 */
export function PulseTrack({ status, step, errorMessage }: Props) {
  const phase = PHASE[status]
  const width = `${(phase / (NODES - 1)) * 100}%`

  /** 第 i 个节点的样式：已过为 done，当前为 active/终态色，未到为默认 */
  const nodeClass = (i: number) => {
    if (i > phase) return 'pulse-node'
    if (i < phase) return 'pulse-node done'
    if (status === 'running') return 'pulse-node active'
    if (status === 'success') return 'pulse-node ok'
    if (status === 'failed') return 'pulse-node err'
    if (status === 'cancelled') return 'pulse-node err'
    return 'pulse-node active'
  }

  return (
    <div>
      <div className="pulse-track" role="img"
           aria-label={`任务状态：${status}${step ? `，当前步骤 ${step}` : ''}`}>
        <div className="pulse-line" />
        <div className="pulse-fill" style={{ width }} />
        {Array.from({ length: NODES }).map((_, i) => (
          <span key={i} className={nodeClass(i)} />
        )).reduce<React.ReactNode[]>((acc, node, i) => (
          // 节点之间插入弹性占位，把三点均匀推开
          i === 0 ? [node] : [...acc, <span key={`s${i}`} className="pulse-spacer" />, node]
        ), [])}
      </div>
      {step && <div className="pulse-step">{step}</div>}
      {status === 'failed' && errorMessage && (
        <div className="pulse-step" style={{ color: 'var(--danger)' }}>{errorMessage}</div>
      )}
    </div>
  )
}
