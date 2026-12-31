import { useState } from 'react'
import { Link } from 'react-router'
import { Waterline } from '../components/Waterline'
import { useSession } from '../features/auth/session'
import { AgentPill } from '../features/landing/AgentPill'
import '../features/landing/landing.css'
import { NightSwitch } from '../features/landing/NightSwitch'
import { TaskStack } from '../features/landing/TaskStack'
import { useWaterScene } from '../features/landing/useWaterScene'
import { useMedia } from '../lib/media'

const NIGHT_KEY = 'fingo-night'

export function HomePage() {
  const signedIn = useSession((session) => session.status === 'signed-in')
  const reducedMotion = useMedia('(prefers-reduced-motion: reduce)')
  const [night, setNight] = useState(() => localStorage.getItem(NIGHT_KEY) === 'yes')
  const [paused, setPaused] = useState(false)
  const moving = !reducedMotion && !paused
  const { canvas, heading, water, ready } = useWaterScene({ night, moving })

  const changeNight = (next: boolean) => {
    localStorage.setItem(NIGHT_KEY, next ? 'yes' : 'no')
    setNight(next)
  }

  const start = (
    <Link to={signedIn ? '/projects' : '/register'} className="sea-glass">
      <span>{signedIn ? 'Go to your projects' : 'Get started'}</span>
    </Link>
  )

  return (
    <div className="landing" data-night={night} data-drawn={ready} data-still={!moving}>
      <canvas ref={canvas} aria-hidden className="landing-canvas" />

      <header className="absolute inset-x-0 top-0 z-20 mx-auto flex max-w-6xl items-center gap-2 px-5 py-4 sm:gap-4 sm:px-8">
        <NightSwitch night={night} onChange={changeNight} />
        <nav aria-label="Main" className="ml-auto flex items-center gap-1 text-sm font-medium">
          <a href="#how" className="nav-link hidden sm:flex">
            How it works
          </a>
          {signedIn ? (
            <Link to="/projects" className="nav-link">
              Projects
            </Link>
          ) : (
            <Link to="/login" className="nav-link">
              Log in
            </Link>
          )}
        </nav>
      </header>

      <main>
        <h1 ref={heading} className="wordmark">
          FINGO
        </h1>

        {/* Starts exactly at the waterline. Everything inside is under water. */}
        <div ref={water} className="landing-water">
          <div className="landing-fallback" aria-hidden>
            <Waterline />
            <div className="water grow" />
          </div>

          <section className="relative grid min-h-[55svh] content-center justify-items-center gap-7 px-6 pt-24 pb-10 text-center">
            <p className="landing-tagline">Give it a goal. FINGO gets it done.</p>
            {start}
            <AgentPill />
          </section>

          <section
            id="how"
            className="relative mx-auto grid max-w-5xl gap-12 px-6 py-28 lg:grid-cols-[5fr_6fr] lg:items-start lg:gap-20 lg:py-40"
          >
            <div className="lg:sticky lg:top-32">
              <h2 className="font-display text-[2.6rem] leading-[1.08] font-medium sm:text-5xl">
                <span className="block">You describe it.</span> FINGO does the work.
              </h2>
              <p className="mt-6 max-w-md text-lg leading-relaxed">
                FINGO reads your goal, plans the site, writes the files and checks the result in a real browser.
              </p>
              <p className="mt-4 max-w-md leading-relaxed">
                This is a demo of one task. FINGO is in early development: today you can create projects and save
                your goals, and building comes next.
              </p>
            </div>
            <TaskStack paused={!moving && !reducedMotion} />
          </section>

          <section className="relative grid min-h-[85svh] content-start justify-items-center gap-8 px-6 pt-24 text-center">
            <h2 className="max-w-2xl font-display text-5xl leading-[1.05] font-medium text-balance sm:text-6xl">
              What should FINGO build for you?
            </h2>
            {start}
            {!reducedMotion && (
              <button
                type="button"
                onClick={() => setPaused(!paused)}
                className="min-h-11 rounded-full px-5 text-sm font-medium underline underline-offset-4"
              >
                {paused ? 'Resume motion' : 'Pause motion'}
              </button>
            )}
          </section>
        </div>
      </main>
    </div>
  )
}
