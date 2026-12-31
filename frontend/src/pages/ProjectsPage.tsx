import { useEffect, useId, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { AppHeader } from '../components/AppHeader'
import { Button, FieldNote, Problem } from '../components/ui'
import { createProject, formatDate, listProjects, type Project } from '../features/projects/api'
import { nameFrom } from '../features/projects/name'
import { PromptBar } from '../features/projects/PromptBar'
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
      const project = await createProject({ name: name.trim() || nameFrom(goal) || 'New website', goal })
      await navigate(`/projects/${project.id}`)
    } catch (cause) {
      setErrors(toFormErrors(cause))
      setBusy(false)
    }
  }

  return (
    <form onSubmit={(event) => void submit(event)} noValidate className="mx-auto max-w-3xl pt-4 sm:pt-10">
      <h1 className="text-center">
        <label htmlFor={goalId} className="font-display text-4xl font-medium sm:text-5xl">
          What do you want to build?
        </label>
      </h1>
      <div className="mt-6">
        <PromptBar
          id={goalId}
          value={goal}
          onChange={setGoal}
          placeholder="A one-page site for my bakery"
          action={busy ? 'Creating project…' : 'Create project'}
          busy={busy}
          invalid={Boolean(errors.fields.goal)}
        />
      </div>
      <div className="px-6">
        <FieldNote id={`${goalId}-note`} errors={errors.fields.goal} />
        <div className="mt-2 flex items-center gap-3 text-sm">
          <label htmlFor={`${goalId}-name`} className="shrink-0">
            Project name
          </label>
          <input
            id={`${goalId}-name`}
            maxLength={80}
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder={nameFrom(goal) || 'Taken from your description'}
            aria-invalid={Boolean(errors.fields.name)}
            aria-describedby={`${goalId}-name-note`}
            className="min-h-11 min-w-0 flex-1 truncate bg-transparent text-base placeholder:text-white/80 sm:text-sm"
          />
        </div>
        <FieldNote id={`${goalId}-name-note`} errors={errors.fields.name} />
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
        className="grid gap-x-6 rounded-lg px-4 py-4 transition-colors hover:bg-white/10 sm:grid-cols-[1fr_auto]"
      >
        <span className="min-w-0 truncate font-display text-2xl font-semibold">{project.name}</span>
        <time dateTime={project.created_at} className="text-sm text-white/85 sm:self-center">
          {formatDate(project.created_at)}
        </time>
        <span className="min-w-0 truncate text-white/85">{project.goal}</span>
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
        <Button onClick={() => setAttempt(attempt + 1)}>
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
      <ul className="-mx-4 grid gap-1">
        {result.data.map((project) => (
          <ProjectRow key={project.id} project={project} />
        ))}
      </ul>
      {result.meta.pages > 1 && (
        <nav aria-label="Project pages" className="mt-8 flex items-center gap-4 text-sm">
          <Button disabled={page === 1} onClick={() => setPage(page - 1)}>
            Newer
          </Button>
          <span>
            Page {result.meta.page} of {result.meta.pages}
          </span>
          <Button disabled={page === result.meta.pages} onClick={() => setPage(page + 1)}>
            Older
          </Button>
        </nav>
      )}
    </>
  )
}

export function ProjectsPage() {
  return (
    <>
      <AppHeader />
      <main className="mx-auto w-full max-w-6xl px-6 pt-8 pb-16">
        <NewProject />
        <section aria-labelledby="your-projects" className="panel mt-14 p-6 sm:p-8">
          <h2 id="your-projects" className="mb-5 font-display text-3xl font-medium">
            Your projects
          </h2>
          <ProjectList />
        </section>
      </main>
    </>
  )
}
