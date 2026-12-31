import { useState } from 'react'
import { Link } from 'react-router'
import { useSession } from '../features/auth/session'
import { Button } from './ui'

export function AppHeader() {
  const { user, logOut } = useSession()
  const [failed, setFailed] = useState(false)
  return (
    <header className="mx-auto flex w-full max-w-4xl items-center gap-4 px-6 py-5">
      <Link to="/projects" className="mr-auto font-display text-2xl font-semibold">
        FINGO
      </Link>
      <p className="hidden truncate text-sm text-ink-soft sm:block">{user?.email}</p>
      <Button tone="quiet" onClick={() => void logOut().catch(() => setFailed(true))}>
        {failed ? 'Log out failed. Try again' : 'Log out'}
      </Button>
    </header>
  )
}
