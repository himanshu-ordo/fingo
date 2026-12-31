import { useEffect, useId, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { AppHeader } from '../components/AppHeader'
import { Button, Field, FieldNote, Problem } from '../components/ui'
import { Waterline } from '../components/Waterline'
import { createProject, formatDate, listProjects, type Project } from '../features/projects/api'
import { toFormErrors, type Page } from '../lib/api'

function NewProject() {
  const navigate = useNavigate()
  const goalId = useId()
  const [goal, setGoal] = useState('')
  const [name, setName] = useState('')
  const [busy, setBusy] = useState(false)
  const [errors, setErrors] = useState<ReturnType<typeof toFormErrors>>({ form: null, fields: {} })

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setBusy(true)
    try {
      const project = await createProject({ name, goal })
      await navigate(`/projects/${project.id}`)
    } catch (cause) {
      setErrors(toFormErrors(cause))
      setBusy(false)
    }
  }

  return (
    <form onSubmit={(event) => void submit(event)} noValidate>
      <h1>
        <label htmlFor={goalId} className="font-display text-4xl font-medium sm:text-5xl">
          What do you want to build?
        </label>
      </h1>
      <textarea
        id={goalId}
        rows={3}
        maxLength={4000}
        value={goal}
        onChange={(event) => setGoal(event.target.value)}
        placeholder="A one-page site for my bakery, with a menu, opening hours and a map"
        aria-invalid={Boolean(errors.fields.goal)}
        aria-describedby={`${goalId}-note`}
        className="mt-5 block w-full resize-y rounded-lg border border-line bg-white px-5 py-4 text-lg placeholder:text-ink-soft aria-invalid:border-coral-deep"
      />
      <FieldNote id={`${goalId}-note`} errors={errors.fields.goal} />
      <div className="mt-4 grid items-start gap-4 sm:grid-cols-[1fr_auto]">
        <Field
          label="Project name"
          maxLength={80}
          value={name}
          onChange={(event) => setName(event.target.value)}
          errors={errors.fields.name}
        />
        <Button type="submit" disabled={busy} className="sm:mt-7">
          {busy ? 'Creating project…' : 'Create project'}
        </Button>
      </div>
      {errors.form && (
        <div className="mt-4">
          <Problem>{errors.form}</Problem>
        </div>
      )}
    </form>
  )
}

function ProjectRow({ project }: { project: Project }) {
  return (
    <li>
      <Link
        to={`/projects/${project.id}`}
        className="grid gap-x-6 rounded-lg px-4 py-4 transition-colors hover:bg-white/10 sm:-mx-4 sm:grid-cols-[1fr_auto]"
      >
        <span className="min-w-0 truncate font-display text-2xl font-semibold">{project.name}</span>
        <time dateTime={project.created_at} className="text-sm text-white/80 sm:self-center">
          {formatDate(project.created_at)}
        </time>
        <span className="min-w-0 truncate text-white/80">{project.goal}</span>
      </Link>
    </li>
  )
}

function ProjectList() {
  const [page, setPage] = useState(1)
  const [attempt, setAttempt] = useState(0)
  const [result, setResult] = useState<Page<Project> | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let current = true
    listProjects(page).then(
      (next) => {
        if (!current) return
        setResult(next)
        setError(null)
      },
      (cause: unknown) => current && setError(toFormErrors(cause).form),
    )
    return () => {
      current = false
    }
  }, [page, attempt])

  if (error) {
    return (
      <div role="alert" className="grid justify-items-start gap-4">
        <p>Your projects did not load. {error}</p>
        <Button tone="light" onClick={() => setAttempt(attempt + 1)}>
          Try again
        </Button>
      </div>
    )
  }
  if (!result) return <p role="status">Loading your projects…</p>
  if (result.meta.count === 0) {
    return <p className="max-w-prose text-white/85">No projects yet. Describe one above to create it.</p>
  }
  return (
    <>
      <ul className="-mx-4 grid gap-1 sm:mx-0">
        {result.data.map((project) => (
          <ProjectRow key={project.id} project={project} />
        ))}
      </ul>
      {result.meta.pages > 1 && (
        <nav aria-label="Project pages" className="mt-8 flex items-center gap-4 text-sm">
          <Button tone="light" disabled={page === 1} onClick={() => setPage(page - 1)}>
            Newer
          </Button>
          <span>
            Page {result.meta.page} of {result.meta.pages}
          </span>
          <Button tone="light" disabled={page === result.meta.pages} onClick={() => setPage(page + 1)}>
            Older
          </Button>
        </nav>
      )}
    </>
  )
}

export function ProjectsPage() {
  return (
    <div className="flex min-h-svh flex-col">
      <AppHeader />
      <main className="flex grow flex-col">
        <div className="mx-auto w-full max-w-4xl px-6 pt-8 pb-14">
          <NewProject />
        </div>
        <Waterline />
        <section aria-labelledby="your-projects" className="water grow">
          <div className="mx-auto w-full max-w-4xl px-6 pt-10 pb-20">
            <h2 id="your-projects" className="mb-5 font-display text-3xl font-medium">
              Your projects
            </h2>
            <ProjectList />
          </div>
        </section>
      </main>
    </div>
  )
}
