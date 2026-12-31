// Runs inside the tested page, in a world of its own that the page's scripts cannot see or change.
;(() => {
  const root = document.documentElement
  const visible = (element) => {
    const box = element.getBoundingClientRect()
    return box.width > 0 && box.height > 0 && element.checkVisibility({ opacityProperty: true, visibilityProperty: true })
  }
  const short = (text) => String(text ?? '').trim().replace(/\s+/g, ' ').slice(0, 40)
  const SAMPLES = {
    email: 'ada@example.com', tel: '+351 912 345 678', url: 'https://example.com', number: '3', range: null,
    date: '2030-05-20', time: '10:30', 'datetime-local': '2030-05-20T10:30', month: '2030-05', week: '2030-W20',
    color: null, hidden: null, file: null, checkbox: null, radio: null, submit: null, button: null, reset: null, image: null,
  }
  const CONTROLS =
    'button, [role="button"], [role="tab"], [role="switch"], input[type="submit"], input[type="button"], input[type="checkbox"], input[type="radio"], summary, select'

  // By element, because a button may rename itself. By name too, because a shop has fifty that say
  // “Buy”, and because this starts empty when the page loads again.
  const done = new WeakSet()

  // The last to hear of it, so the page had its chance to do something with the form. The browser
  // would wait for a new page now, but no website without a server can answer.
  let unanswered = false
  addEventListener('submit', (event) => {
    if (event.defaultPrevented) return
    event.preventDefault()
    unanswered = true
  })

  globalThis.fingo = {
    /** Whether a form was sent and nothing in the page took care of it. */
    sent() {
      const was = unanswered
      unanswered = false
      return was
    },
    /** What a visitor would notice before touching anything. */
    look() {
      const seen = [...document.querySelectorAll('img, svg, canvas, video')].some(visible)
      const missing = [...document.querySelectorAll('a[href^="#"]')]
        .map((link) => [short(link.innerText || link.ariaLabel), decodeURIComponent(link.getAttribute('href').slice(1))])
        .filter(([, id]) => id && id !== 'top' && !document.getElementById(id) && !document.getElementsByName(id).length)
      return {
        title: short(document.title),
        blank: !document.body?.innerText.trim() && !seen,
        viewport: Boolean(document.querySelector('meta[name="viewport"]')),
        missing: missing.slice(0, 10),
      }
    },
    /** How far the page sticks out to the side, and because of what. */
    width() {
      const wide = root.scrollWidth - root.clientWidth
      if (wide <= 1) return null
      let worst = null
      for (const element of document.body.querySelectorAll('*')) {
        const { right } = element.getBoundingClientRect()
        // The innermost of those that stick out equally far is the cause.
        if (right > root.clientWidth + 1 && right >= (worst?.right ?? 0)) worst = { element, right }
      }
      const { element } = worst ?? {}
      const name = element && element.tagName.toLowerCase() + (element.classList[0] ? `.${element.classList[0]}` : '')
      return { wide, name: name ?? '' }
    },
    /** Pages often show their parts only once someone scrolls to them. */
    async scroll() {
      const pause = () => new Promise((resolve) => setTimeout(resolve, 60))
      for (let y = 0; y < Math.min(root.scrollHeight, 12_000); y += innerHeight * 0.8) {
        scrollTo({ top: y, behavior: 'instant' })
        await pause()
      }
      scrollTo({ top: 0, behavior: 'instant' })
      await pause()
    },
    fill() {
      let count = 0
      for (const field of document.querySelectorAll('input, textarea')) {
        const sample = field.tagName === 'TEXTAREA' ? 'Hello, this is a test.' : field.type in SAMPLES ? SAMPLES[field.type] : 'Test'
        if (!sample || field.value || field.disabled || field.readOnly || !visible(field)) continue
        // The way that frameworks notice too.
        const type = field.tagName === 'TEXTAREA' ? HTMLTextAreaElement : HTMLInputElement
        Object.getOwnPropertyDescriptor(type.prototype, 'value').set.call(field, sample)
        field.dispatchEvent(new Event('input', { bubbles: true }))
        field.dispatchEvent(new Event('change', { bubbles: true }))
        count += 1
      }
      return count
    },
    /** The next control that was not tried yet. It is marked, so that the browser can find it. */
    next(tried) {
      document.querySelector('[data-fingo-next]')?.removeAttribute('data-fingo-next')
      for (const element of document.querySelectorAll(CONTROLS)) {
        if (done.has(element) || element.disabled || element.ariaDisabled === 'true' || !visible(element)) continue
        const label = element.labels?.[0]?.innerText
        const name = short(element.ariaLabel || element.innerText || label || element.value || element.title) || element.tagName.toLowerCase()
        const kind = element.tagName === 'SELECT' ? 'select' : /^(checkbox|radio)$/.test(element.type) ? 'choice' : 'button'
        const key = `${kind} ${name}`
        if (tried.includes(key)) continue
        done.add(element)
        element.setAttribute('data-fingo-next', '')
        // These may rightly do nothing: they are already chosen.
        const chosen =
          element.checked || [element.ariaPressed, element.ariaSelected].includes('true') || Boolean(element.ariaCurrent) ||
          /(^|[\s_-])(active|selected|current)([\s_-]|$)/.test(element.getAttribute('class') ?? '')
        return { key, kind, name, chosen }
      }
      return null
    },
    /** Different after anything that a visitor could notice. */
    state() {
      const fields = [...document.querySelectorAll('input, textarea, select')].map((one) => `${one.value}${one.checked}`)
      const media = [...document.querySelectorAll('video, audio')].map((one) => one.paused)
      const open = [...document.querySelectorAll('dialog, [popover]')].map((one) => visible(one))
      const drawn = document.querySelector('canvas') ? performance.now() : 0
      return JSON.stringify([root.outerHTML.replaceAll(' data-fingo-next=""', ''), fields, media, open, scrollX, scrollY, drawn])
    },
  }
})()
