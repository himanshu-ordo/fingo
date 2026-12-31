import { useEffect } from 'react'
import { Navigate, Outlet, useLocation } from 'react-router'
import { Button } from '../../components/ui'
import { useSession } from './session'

/** Finds out who is signed in before showing any page. */
export function SessionGate() {
  const { status, load } = useSession()

  useEffect(() => {
    void load()
  }, [load])

  if (status === 'loading') {
    return (
      <p role="status" className="grid min-h-svh place-content-center text-ink-soft">
        Loading…
      </p>
    )
  }
  if (status === 'unavailable') {
    return (
      <main className="grid min-h-svh place-content-center justify-items-center gap-4 px-6 text-center">
        <h1 className="font-display text-4xl">FINGO could not be reached</h1>
        <p className="text-ink-soft">Check your connection, then try again.</p>
        <Button onClick={() => void load()}>Try again</Button>
      </main>
    )
  }
  return <Outlet />
}

export function RequireUser() {
  const { status } = useSession()
  const location = useLocation()
  if (status === 'signed-in') return <Outlet />
  // Kept in router state, not in the address, so a link cannot choose where it leads.
  return <Navigate to="/login" replace state={{ from: location.pathname }} />
}

export function GuestOnly() {
  const { status } = useSession()
  const state = useLocation().state as { from?: string } | null
  return status === 'signed-in' ? <Navigate to={state?.from ?? '/projects'} replace /> : <Outlet />
}
