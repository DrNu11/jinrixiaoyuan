import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

/**
 * 冒烟：确认关键设计令牌在样式表中确实存在。
 * 直接读文件而不是 `?raw` 导入 —— 后者会被 CSS 管线处理成空串。
 */
const css = readFileSync(resolve(__dirname, '../styles/index.css'), 'utf-8')

describe('设计令牌契约', () => {
  it('定义了全部必需的颜色变量', () => {
    for (const v of ['--background', '--surface', '--surface-secondary', '--text-primary',
                     '--text-secondary', '--border', '--accent', '--success',
                     '--warning', '--danger']) {
      expect(css, `缺少 ${v}`).toContain(v)
    }
  })

  it('尊重 prefers-reduced-motion', () => {
    expect(css).toContain('prefers-reduced-motion')
  })

  it('定义了任务状态脉冲轨道的样式', () => {
    for (const c of ['.pulse-track', '.pulse-line', '.pulse-node', '.pulse-fill']) {
      expect(css, `缺少 ${c}`).toContain(c)
    }
  })

  it('使用 SF Pro 系统字体栈', () => {
    expect(css).toContain('SF Pro Display')
    expect(css).toContain('-apple-system')
  })

  it('移动端有断点适配', () => {
    expect(css).toMatch(/@media \(max-width:\s*860px\)/)
  })
})
