import { createContext, useCallback, useContext, useMemo, useState } from 'react'

type Kind = 'info' | 'success' | 'error'
interface Toast { id: number; kind: Kind; text: string }

const Ctx = createContext<(kind: Kind, text: string) => void>(() => {})

/** 轻量提示：右下角浮层，自动消失。 */
export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [items, setItems] = useState<Toast[]>([])
  const push = useCallback((kind: Kind, text: string) => {
    const id = Date.now() + Math.floor(performance.now())
    setItems((v) => [...v, { id, kind, text }])
    setTimeout(() => setItems((v) => v.filter((t) => t.id !== id)), 4200)
  }, [])
  const value = useMemo(() => push, [push])

  const color: Record<Kind, string> = {
    info: 'var(--text-primary)', success: 'var(--success)', error: 'var(--danger)',
  }
  return (
    <Ctx.Provider value={value}>
      {children}
      <div style={{ position: 'fixed', right: 20, bottom: 20, zIndex: 60,
                    display: 'flex', flexDirection: 'column', gap: 8 }}
           role="status" aria-live="polite">
        {items.map((t) => (
          <div key={t.id} className="card"
               style={{ padding: '10px 14px', boxShadow: 'var(--shadow-2)',
                        borderLeft: `3px solid ${color[t.kind]}`, maxWidth: 380 }}>
            {t.text}
          </div>
        ))}
      </div>
    </Ctx.Provider>
  )
}

export const useToast = () => useContext(Ctx)
