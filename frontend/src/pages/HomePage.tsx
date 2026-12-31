import { Link } from 'react-router'
import { buttonClass } from '../components/button-class'
import { Waterline } from '../components/Waterline'
import { useSession } from '../features/auth/session'

/** A simple front door until the full landing page is built. */
export function HomePage() {
  const signedIn = useSession((session) => session.status === 'signed-in')
  return (
    <div className="flex min-h-svh flex-col">
      <header className="flex justify-end px-6 py-5">
        {!signedIn && (
          <Link to="/login" className={buttonClass('quiet')}>
            Log in
          </Link>
        )}
      </header>
      <main className="flex grow flex-col">
        <div className="flex grow items-end justify-center">
          <h1 className="-mb-[0.36em] font-display text-[clamp(6rem,27vw,22rem)] leading-none font-medium">
            FINGO
          </h1>
        </div>
        {/* Positioned, so the water is drawn over the foot of the letters. */}
        <div className="relative">
          <Waterline />
          <div className="water grid min-h-[46svh] content-center justify-items-center gap-8 px-6 py-16 text-center">
            <p className="font-display text-3xl text-balance sm:text-4xl">Give it a goal. FINGO gets it done.</p>
            <Link to={signedIn ? '/projects' : '/register'} className={buttonClass('light')}>
              {signedIn ? 'Go to your projects' : 'Get started'}
            </Link>
          </div>
        </div>
      </main>
    </div>
  )
}
