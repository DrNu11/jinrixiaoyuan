import { Navigate, Route, Routes } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { api } from './api/client'
import { Layout } from './components/Layout'
import { Login } from './pages/Login'
import { Dashboard } from './pages/Dashboard'
import { TaskNew } from './pages/TaskNew'
import { TaskDetail } from './pages/TaskDetail'
import { Accounts } from './pages/Accounts'
import { History } from './pages/History'
import { SettingsPage } from './pages/Settings'

/** 路由守卫：未登录跳登录页。 */
function RequireAuth({ children }: { children: React.ReactNode }) {
  const { data, isLoading, isError } = useQuery({
    queryKey: ['me'],
    queryFn: api.me,
    retry: false,
  })
  if (isLoading) {
    return <div style={{ padding: 48, color: 'var(--text-secondary)' }}>正在校验会话…</div>
  }
  if (isError || !data) return <Navigate to="/login" replace />
  return <>{children}</>
}

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route element={<RequireAuth><Layout /></RequireAuth>}>
        <Route path="/" element={<Dashboard />} />
        <Route path="/tasks/new" element={<TaskNew />} />
        <Route path="/tasks/:uid" element={<TaskDetail />} />
        <Route path="/history" element={<History />} />
        <Route path="/accounts" element={<Accounts />} />
        <Route path="/settings" element={<SettingsPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
