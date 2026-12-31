import { Button, Problem } from '../../components/ui'
import type { ProjectFile } from '../files/api'
import type { Finding, Report } from './api'
import { useTesting } from './useTesting'

const TITLES: Record<Report['checks'][number]['name'], string> = {
  files: 'Files and links',
  loading: 'Opening the pages',
  scripts: 'Scripts',
  phone: 'Phone screens',
  controls: 'Buttons and forms',
}

const count = (number: number, one: string) => `${number} ${one}${number === 1 ? '' : 's'}`

interface Props {
  projectId: string
  files: ProjectFile[]
  /** Hands the report to the AI. Missing if the AI cannot work now. */
  onFix?: (report: Report) => void
  unsaved: boolean
}

export function TestPanel({ projectId, files, onFix, unsaved }: Props) {
  const { enabled, report, outdated, job, starting, error, start } = useTesting(projectId, files)
  if (!enabled && !error) return null
  if (files.length === 0 && !report) return null
  const busy = starting || job !== null

  return (
    <section aria-labelledby="test" className="panel mt-6 p-5 sm:px-8 sm:py-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="max-w-xl">
          <h2 id="test" className="font-display text-3xl font-medium">
            Test
          </h2>
          <p className="mt-1">
            Opens your pages in a real browser, as on a computer and on a phone, and tries the buttons and forms.
          </p>
        </div>
        <Button disabled={busy || !enabled} onClick={() => void start()}>
          {busy ? 'Testing…' : report ? 'Test again' : 'Test my website'}
        </Button>
      </div>
      <p role="status" className="not-empty:mt-5">
        {busy && `${job?.progress?.line ?? 'Waiting to start'}. This takes up to a minute.`}
      </p>
      {error && !busy && (
        <div className="mt-5">
          <Problem>{error}</Problem>
        </div>
      )}
      {report && !busy && <Results report={report} outdated={outdated} unsaved={unsaved} onFix={onFix} />}
    </section>
  )
}

function Results({
  report,
  outdated,
  unsaved,
  onFix,
}: Pick<Props, 'onFix' | 'unsaved'> & { report: Report; outdated: boolean }) {
  const found = report.checks.flatMap((check) => check.problems)
  const problems = found.filter((one) => one.level === 'problem').length
  const pictures = report.pages.filter((page) => Object.keys(page.pictures).length > 0)
  return (
    <div className="mt-6 border-t border-white/20 pt-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h3 className="text-lg font-medium">
            {problems > 0 ? `${count(problems, 'problem')} found` : 'Your website works'}
          </h3>
          <p className="mt-0.5 text-sm">
            {report.pages.length > 0 &&
              `Opened ${count(report.pages.length, 'page')} and pressed ${count(report.tried, 'button')}. `}
            {outdated && 'You have changed the website since this test.'}
          </p>
        </div>
        {problems > 0 && !outdated && onFix && (
          <Button disabled={unsaved} onClick={() => onFix(report)}>
            Let FINGO fix this
          </Button>
        )}
      </div>

      <ul className="mt-5 grid gap-3">
        {report.checks.map(({ name, done, problems: findings }) => {
          const failed = findings.some((one) => one.level === 'problem')
          return (
            <li key={name} className="grid grid-cols-[1.5rem_1fr] gap-x-3">
              <Mark state={!done ? 'skipped' : failed ? 'failed' : 'passed'} />
              <div className="min-w-0">
                <p className="font-medium">
                  {TITLES[name]}
                  <span className="sr-only">{!done ? ': not tested' : failed ? ': problems' : ': fine'}</span>
                </p>
                {!done && <p className="text-sm">Not tested, because there is no index.html to open.</p>}
                {findings.length > 0 && (
                  <ul className="mt-1 grid gap-1 text-sm">
                    {findings.map((finding, index) => (
                      <li key={index} className="wrap-anywhere">
                        <Place {...finding} />
                        {finding.level === 'hint' && 'Hint: '}
                        {finding.message}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </li>
          )
        })}
      </ul>
      {report.skipped.length > 0 && (
        <p className="mt-4 text-sm wrap-anywhere">Not opened, to keep the test short: {report.skipped.join(', ')}.</p>
      )}

      {pictures.length > 0 && (
        <ul aria-label="Pictures" className="mt-7 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
          {pictures.map(({ page, pictures: { computer, phone } }) => (
            <li key={page}>
              <div className="flex h-44 gap-3">
                <Picture link={computer} name={`${page} on a computer`} className="min-w-0 flex-1" />
                <Picture link={phone} name={`${page} on a phone`} className="w-20 shrink-0" />
              </div>
              <p className="mt-2 truncate font-mono text-sm">{page}</p>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function Place({ path, line, page }: Finding) {
  const place = path ?? page
  if (!place) return null
  return (
    <span className="font-mono">
      {place}
      {path && line && `, line ${line}`}:{' '}
    </span>
  )
}

function Picture({ link, name, className }: { link?: string; name: string; className: string }) {
  if (!link) return null
  return (
    <a href={link} target="_blank" rel="noopener noreferrer" className={`overflow-hidden rounded-md bg-white ${className}`}>
      <img src={link} alt={name} loading="lazy" className="size-full object-cover object-top" />
    </a>
  )
}

const MARKS = {
  passed: { path: 'M5 12.5l4.5 4.5L19 7.5', className: 'text-lime' },
  failed: { path: 'M12 6v7m0 4v.5', className: 'text-coral-pale' },
  skipped: { path: 'M7 12h10', className: 'text-white/70' },
}

function Mark({ state }: { state: keyof typeof MARKS }) {
  const { path, className } = MARKS[state]
  return (
    <svg
      aria-hidden
      viewBox="0 0 24 24"
      className={`size-6 ${className}`}
      fill="none"
      stroke="currentColor"
      strokeWidth="2.4"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={path} />
    </svg>
  )
}
