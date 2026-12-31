import { useCallback, useEffect, useRef, useState } from 'react'
import { toFormErrors } from '../../lib/api'
import type { ProjectFile } from '../files/api'
import { openPreview, readNews, type PageProblem } from './api'

const START = 'index.html'
const SLOW_MS = 20_000
const SILENT_MS = 3_000
const MOST_PROBLEMS = 20

/** Keeps the preview the same as the saved files, and on the page that the user is looking at. */
export function usePreview(projectId: string, files: ProjectFile[]) {
  const frame = useRef<HTMLIFrameElement>(null)
  const [shown, setShown] = useState<{ url: string; src: string } | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [page, setPage] = useState(START)
  const [problems, setProblems] = useState<PageProblem[]>([])
  const now = useRef({ page: START, visit: 0, busy: false, again: false, gone: false, renewed: 0 })

  const update = useCallback(
    async (to?: string) => {
      const state = now.current
      if (to) state.page = to
      // One at a time, or an older answer could arrive last and win.
      if (state.busy) {
        state.again = true
        return
      }
      state.busy = true
      do {
        state.again = false
        try {
          const { url } = await openPreview(projectId)
          if (state.gone) return
          state.visit += 1
          setProblems([])
          setError(null)
          setLoading(true)
          setShown({ url, src: `${url}${encodeURI(state.page)}?v=${state.visit}` })
        } catch (cause) {
          if (state.gone) return
          setError(toFormErrors(cause).form)
          setLoading(false)
        }
      } while (state.again)
      state.busy = false
    },
    [projectId],
  )

  const possible = files.some((file) => file.path === START)
  // Loading the list again gives new objects, but mostly the same files.
  const contents = files.map((file) => `${file.id} ${file.version}`).join()
  useEffect(() => {
    if (!possible) return
    // A moment later, so that several changes at once are one update.
    const timer = setTimeout(() => void update(), 0)
    return () => clearTimeout(timer)
  }, [possible, contents, update])
  useEffect(() => {
    const state = now.current
    state.gone = false
    return () => {
      state.gone = true
    }
  }, [])

  useEffect(() => {
    const listen = (event: MessageEvent) => {
      // Only this one frame may speak. Its origin is always "null", so that says nothing.
      const news = event.source === frame.current?.contentWindow ? readNews(event.data) : null
      if (!news) return
      const state = now.current
      if (news.type === 'error') {
        setProblems((old) => (old.length < MOST_PROBLEMS ? [...old, news] : old))
        return
      }
      if (news.type === 'expired' && Date.now() - state.renewed > 60_000) {
        state.renewed = Date.now()
        void update()
        return
      }
      // The page may have been deleted since the last time.
      if (news.type === 'missing' && news.page === state.page && news.page !== START && loading) {
        void update(START)
        return
      }
      state.page = news.page
      setPage(news.page)
      setLoading(false)
    }
    addEventListener('message', listen)
    return () => removeEventListener('message', listen)
  }, [update, loading])

  // A frame cannot say that it did not load, so silence has to.
  const fail = useCallback(() => {
    setLoading(false)
    setError('The preview did not load.')
  }, [])
  useEffect(() => {
    if (!loading || !shown) return
    const timer = setTimeout(fail, SLOW_MS)
    return () => clearTimeout(timer)
  }, [loading, shown, fail])
  const [finished, setFinished] = useState<string | null>(null)
  useEffect(() => {
    if (!loading || !shown || finished !== shown.src) return
    const timer = setTimeout(fail, SILENT_MS)
    return () => clearTimeout(timer)
  }, [loading, shown, finished, fail])

  return {
    frame,
    possible,
    shown,
    loading,
    error,
    page,
    problems,
    refresh: () => {
      setLoading(true)
      setError(null)
      void update()
    },
    onLoad: () => setFinished(shown?.src ?? null),
  }
}
