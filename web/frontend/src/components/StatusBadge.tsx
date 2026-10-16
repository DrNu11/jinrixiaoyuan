import type { TaskStatus } from '../api/types'

const LABEL: Record<TaskStatus, string> = {
  pending: '等待中', running: '执行中', success: '成功', failed: '失败', cancelled: '已取消',
}

/** 任务状态徽标：颜色由状态决定，圆点跟随文字色。 */
export function StatusBadge({ status }: { status: TaskStatus }) {
  return (
    <span className={`badge badge-${status}`}>
      <span className="badge-dot" aria-hidden="true" />
      {LABEL[status]}
    </span>
  )
}

export const statusLabel = (s: TaskStatus) => LABEL[s]
