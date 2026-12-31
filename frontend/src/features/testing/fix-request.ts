import type { Report } from './api'

const LONGEST = 2000

/** Asks the AI to repair what a test found. Leaves out what does not fit. */
export function fixRequest(report: Report) {
  let text = 'Fix these problems, which a test in a browser found:'
  for (const { problems } of report.checks) {
    for (const { level, message, page, path, line } of problems) {
      if (level === 'hint') continue
      const where = path ? `${path}${line ? `, line ${line}` : ''}` : page
      const next = `\n- ${where ? `${where}: ` : ''}${message}`
      if (text.length + next.length > LONGEST) return text
      text += next
    }
  }
  return text
}
