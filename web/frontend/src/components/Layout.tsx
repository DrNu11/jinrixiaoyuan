import { useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import {
  Activity, History, LayoutDashboard, LogOut, Menu, PlayCircle, Settings as Cog, Users, X,
} from 'lucide-react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../api/client'

const NAV = [
  { to: '/', label: '概览', icon: LayoutDashboard, end: true },
  { to: '/tasks/new', label: '执行任务', icon: PlayCircle },
  { to: '/history', label: '任务历史', icon: History },
  { to: '/accounts', label: '账号配置', icon: Users },
  { to: '/settings', label: '系统设置', icon: Cog },
]

/** 应用外壳：桌面左导航 + 顶部状态栏；移动端抽屉。 */
export function Layout() {
  const [drawer, setDrawer] = useState(false)
  const nav = useNavigate()
  const qc = useQueryClient()

  const { data: dash } = useQuery({
    queryKey: ['dashboard'],
    queryFn: api.dashboard,
    refetchInterval: 15000,
  })

  const logout = async () => {
    try { await api.logout() } catch { /* 忽略：无论如何都要回登录页 */ }
    qc.clear()
    nav('/login', { replace: true })
  }

  const NavList = ({ onPick }: { onPick?: () => void }) => (
    <>
      {NAV.map(({ to, label, icon: Icon, end }) => (
        <NavLink key={to} to={to} end={end} className="side-link" onClick={onPick}>
          <Icon size={16} strokeWidth={1.8} />
          {label}
        </NavLink>
      ))}
    </>
  )

  /** 顶部依赖指示灯 */
  const Dot = ({ ok, label }: { ok?: boolean; label: string }) => (
    <span title={label} style={{ display: 'inline-flex', alignItems: 'center', gap: 6,
                                fontSize: 12, color: 'var(--text-secondary)' }}>
      <span style={{ width: 6, height: 6, borderRadius: 4,
                     background: ok ? 'var(--success)' : 'var(--danger)' }} />
      {label}
    </span>
  )

  return (
    <div style={{ minHeight: '100%' }}>
      {/* 顶部状态栏 */}
      <header style={{ position: 'sticky', top: 0, zIndex: 30,
                       background: 'rgba(245,245,247,0.82)',
                       backdropFilter: 'saturate(180%) blur(20px)',
                       WebkitBackdropFilter: 'saturate(180%) blur(20px)',
                       borderBottom: '1px solid var(--border)' }}>
        <div className="shell" style={{ height: 52, display: 'flex', alignItems: 'center', gap: 16 }}>
          <button className="btn btn-ghost btn-sm mobile-nav" onClick={() => setDrawer(true)}
                  aria-label="打开导航">
            <Menu size={16} />
          </button>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 600 }}>
            <Activity size={16} strokeWidth={2} color="var(--accent)" />
            今日校园 · 签到控制台
          </div>
          <div style={{ flex: 1 }} />
          <div style={{ display: 'flex', gap: 16, alignItems: 'center' }} className="desktop-nav">
            <Dot ok={dash?.worker_alive} label="Worker" />
            <Dot ok={dash?.db_ok} label="数据库" />
            <Dot ok={dash?.redis_ok} label="Redis" />
          </div>
          <button className="btn btn-ghost btn-sm" onClick={logout} title="安全退出">
            <LogOut size={14} /> <span className="desktop-nav">退出</span>
          </button>
        </div>
      </header>

      <div className="shell" style={{ display: 'flex', gap: 32, paddingTop: 24, paddingBottom: 64 }}>
        {/* 桌面侧栏 */}
        <aside className="desktop-nav" style={{ width: 190, flex: '0 0 190px' }}>
          <nav style={{ position: 'sticky', top: 76 }}>
            <NavList />
          </nav>
        </aside>

        <main style={{ flex: 1, minWidth: 0 }}>
          <Outlet />
        </main>
      </div>

      {/* 移动端抽屉 */}
      {drawer && (
        <div style={{ position: 'fixed', inset: 0, zIndex: 50, display: 'flex' }}
             role="dialog" aria-modal="true">
          <div style={{ position: 'absolute', inset: 0, background: 'rgba(0,0,0,0.25)' }}
               onClick={() => setDrawer(false)} />
          <div className="card" style={{ position: 'relative', width: 240, margin: 8,
                                         padding: 12, boxShadow: 'var(--shadow-2)' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                          marginBottom: 12 }}>
              <span style={{ fontWeight: 600 }}>导航</span>
              <button className="btn btn-ghost btn-sm" onClick={() => setDrawer(false)}
                      aria-label="关闭导航"><X size={14} /></button>
            </div>
            <NavList onPick={() => setDrawer(false)} />
          </div>
        </div>
      )}
    </div>
  )
}
