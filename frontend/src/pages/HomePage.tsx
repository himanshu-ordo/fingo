import { Link } from 'react-router'

/** Placeholder until the landing page is built. */
export function HomePage() {
  return (
    <main className="grid min-h-svh place-content-center gap-4 px-6 text-center">
      <h1 className="font-display text-8xl font-medium tracking-tight sm:text-9xl">FINGO</h1>
      <p className="font-display text-2xl text-ink-soft">Give it a goal. FINGO gets it done.</p>
      {import.meta.env.DEV && (
        <Link to="/status" className="mt-4 text-sm text-teal underline underline-offset-4">
          System status
        </Link>
      )}
    </main>
  )
}
