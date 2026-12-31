import { Link } from 'react-router'

export function NotFoundPage() {
  return (
    <main className="grid min-h-svh place-content-center gap-3 px-6 text-center">
      <h1 className="font-display text-5xl">Page not found</h1>
      <Link to="/" className="text-sm text-teal underline underline-offset-4">
        Back to FINGO
      </Link>
    </main>
  )
}
