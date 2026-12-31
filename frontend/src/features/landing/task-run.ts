export interface Step {
  title: string
  seconds: number
  log: string[]
}

/** Demo data: what one task will look like. */
export const DEMO_GOAL = 'A one-page site for my bakery, with a menu, opening hours and a map'

export const DEMO_STEPS: Step[] = [
  {
    title: 'Understanding',
    seconds: 2.6,
    log: ['Reading the goal', 'Found three parts: menu, hours, map'],
  },
  {
    title: 'Planning',
    seconds: 3.1,
    log: ['Choosing one page with four sections', 'Listing files: index.html, style.css, script.js'],
  },
  {
    title: 'Running tools',
    seconds: 4.8,
    log: ['Writing index.html', 'Writing style.css', 'Writing script.js', 'Starting the preview'],
  },
  {
    title: 'Verifying',
    seconds: 3.7,
    log: ['Opening the page', 'Checking the menu on a phone screen', 'Checking links and the map'],
  },
  { title: 'Done', seconds: 1.4, log: ['Packing the files to download'] },
]

export const totalSeconds = (steps: Step[]) => steps.reduce((sum, step) => sum + step.seconds, 0)

export interface Moment {
  /** The step being worked on, or the number of steps once finished. */
  active: number
  /** Time spent on that step. */
  seconds: number
  /** From 0 to 1 within that step. */
  progress: number
  line: string
}

/** What a run looks like a given time after it started. */
export function momentAt(steps: Step[], elapsed: number): Moment {
  let left = Math.max(elapsed, 0)
  for (const [active, step] of steps.entries()) {
    if (left < step.seconds) {
      const progress = left / step.seconds
      return { active, seconds: left, progress, line: step.log[Math.floor(progress * step.log.length)] }
    }
    left -= step.seconds
  }
  return { active: steps.length, seconds: 0, progress: 1, line: '' }
}
