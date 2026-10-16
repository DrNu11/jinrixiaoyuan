import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { PulseTrack } from './PulseTrack'
import { StatusBadge } from './StatusBadge'
import type { TaskStatus } from '../api/types'

describe('PulseTrack', () => {
  it('渲染三个节点并暴露可访问名称', () => {
    const { container } = render(<PulseTrack status="running" step="登录中" />)
    expect(container.querySelectorAll('.pulse-node')).toHaveLength(3)
    expect(screen.getByRole('img').getAttribute('aria-label')).toContain('running')
    expect(screen.getByText('登录中')).toBeInTheDocument()
  })

  it('成功时终态节点使用成功色', () => {
    const { container } = render(<PulseTrack status="success" />)
    expect(container.querySelectorAll('.pulse-node.ok').length).toBeGreaterThan(0)
  })

  it('失败时展示错误信息', () => {
    render(<PulseTrack status="failed" errorMessage="凭据无法解密" />)
    expect(screen.getByText('凭据无法解密')).toBeInTheDocument()
  })

  it('运行中节点带 active 类（呼吸动画）', () => {
    const { container } = render(<PulseTrack status="running" />)
    expect(container.querySelectorAll('.pulse-node.active').length).toBeGreaterThan(0)
  })
})

describe('StatusBadge', () => {
  const cases: [TaskStatus, string][] = [
    ['pending', '等待中'], ['running', '执行中'], ['success', '成功'],
    ['failed', '失败'], ['cancelled', '已取消'],
  ]
  it.each(cases)('%s → %s', (status, label) => {
    render(<StatusBadge status={status} />)
    expect(screen.getByText(label)).toBeInTheDocument()
  })
})
