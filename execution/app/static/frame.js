// Runs before a previewed page's own scripts. The browser treats that page as a website without an
// identity, which keeps FINGO safe but takes some things away. This gives back harmless versions of
// them, and tells FINGO how the page is doing.
;(() => {
  const problem = document.currentScript.dataset.problem
  const page = decodeURIComponent(location.pathname.replace(/^\/p\/[^/]*\//, '')) || 'index.html'
  const tell = (type, more) => {
    if (parent !== window) parent.postMessage({ fingo: 'preview', type, page, ...more }, '*')
  }
  if (problem) {
    tell(problem)
    return
  }

  // Storage that lasts while the preview is open, also from page to page: in the window's name.
  let kept = {}
  try {
    kept = JSON.parse(window.name) ?? {}
  } catch {
    // Something else is in there, or nothing.
  }
  const storage = (name) => {
    const values = new Map(Object.entries(kept[name] ?? {}))
    const save = () => {
      kept[name] = Object.fromEntries(values)
      window.name = JSON.stringify(kept)
    }
    const methods = {
      getItem: (key) => values.get(String(key)) ?? null,
      setItem: (key, value) => {
        values.set(String(key), String(value))
        save()
      },
      removeItem: (key) => {
        values.delete(String(key))
        save()
      },
      clear: () => {
        values.clear()
        save()
      },
      key: (index) => [...values.keys()][index] ?? null,
    }
    return new Proxy(methods, {
      get: (_, key) => (key === 'length' ? values.size : (methods[key] ?? values.get(key))),
      set: (_, key, value) => {
        methods.setItem(key, value)
        return true
      },
      has: (_, key) => key in methods || values.has(key),
      deleteProperty: (_, key) => {
        methods.removeItem(key)
        return true
      },
      ownKeys: () => [...values.keys()],
      getOwnPropertyDescriptor: (_, key) =>
        values.has(key) ? { value: values.get(key), writable: true, enumerable: true, configurable: true } : undefined,
    })
  }
  for (const name of ['localStorage', 'sessionStorage']) {
    Object.defineProperty(window, name, { value: storage(name), configurable: true })
  }
  Object.defineProperty(document, 'cookie', { get: () => '', set: () => {}, configurable: true })

  let reported = 0
  const report = (message, file = '', line = 0) => {
    reported += 1
    if (reported <= 20) tell('error', { message: String(message).slice(0, 300), file: String(file).slice(0, 200), line })
  }
  const nameOf = (address) => String(address ?? '').split(/^https?:\/\/[^/]+\/p\/[^/]+\//).at(-1).split('?')[0]
  addEventListener(
    'error',
    (event) => {
      const { target } = event
      if (target instanceof Element) report(`${nameOf(target.src || target.href)} did not load.`)
      else report(event.message, nameOf(event.filename), event.lineno)
    },
    true,
  )
  addEventListener('unhandledrejection', (event) => report(event.reason?.message ?? event.reason))

  // Most other websites refuse to be shown inside a frame.
  addEventListener(
    'click',
    (event) => {
      const link = event.target instanceof Element && event.target.closest('a[href]')
      if (!link || !/^https?:$/.test(link.protocol) || link.host === location.host) return
      link.target = '_blank'
      link.rel = 'noopener noreferrer'
    },
    true,
  )
  // Not `load`, which waits for every image: one slow image would hide a website that works.
  addEventListener('DOMContentLoaded', () => tell('loaded', { title: document.title.slice(0, 200) }))
})()
