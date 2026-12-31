import { useState, type FormEvent } from 'react'
import { Link, useLocation } from 'react-router'
import { Button, Field, Problem } from '../components/ui'
import { Waterline } from '../components/Waterline'
import { useSession } from '../features/auth/session'
import { toFormErrors } from '../lib/api'

const COPY = {
  register: {
    title: 'Create your account',
    button: 'Create account',
    busy: 'Creating account…',
    other: 'Already have an account?',
    otherLink: 'Log in',
    otherPath: '/login',
  },
  login: {
    title: 'Log in',
    button: 'Log in',
    busy: 'Logging in…',
    other: 'New to FINGO?',
    otherLink: 'Create an account',
    otherPath: '/register',
  },
}

export function AuthPage({ mode }: { mode: keyof typeof COPY }) {
  const copy = COPY[mode]
  const location = useLocation()
  const { register, logIn } = useSession()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [errors, setErrors] = useState<ReturnType<typeof toFormErrors>>({ form: null, fields: {} })

  // On success the session changes and GuestOnly moves on to the next page.
  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setBusy(true)
    try {
      await (mode === 'register' ? register : logIn)({ email, password })
    } catch (cause) {
      setErrors(toFormErrors(cause))
      setBusy(false)
    }
  }

  return (
    <div className="flex min-h-svh flex-col">
      <main className="mx-auto w-full max-w-sm grow px-6 pt-8 pb-14">
        <Link to="/" className="font-display text-2xl font-semibold">
          FINGO
        </Link>
        <h1 className="mt-12 font-display text-5xl leading-none font-medium">{copy.title}</h1>
        <form onSubmit={(event) => void submit(event)} noValidate className="mt-8 grid gap-5">
          {errors.form && <Problem>{errors.form}</Problem>}
          <Field
            label="Email"
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            errors={errors.fields.email}
          />
          <Field
            label="Password"
            type="password"
            autoComplete={mode === 'register' ? 'new-password' : 'current-password'}
            required
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            hint={mode === 'register' ? 'At least 8 characters, and not a common password.' : undefined}
            errors={errors.fields.password}
          />
          <Button type="submit" disabled={busy}>
            {busy ? copy.busy : copy.button}
          </Button>
        </form>
        <p className="mt-6 text-sm text-ink-soft">
          {copy.other}{' '}
          <Link
            to={copy.otherPath}
            state={location.state}
            className="font-medium text-teal underline underline-offset-4"
          >
            {copy.otherLink}
          </Link>
        </p>
      </main>
      <Waterline />
      <div aria-hidden className="water h-[22svh]" />
    </div>
  )
}
