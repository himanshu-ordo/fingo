import { FISH, FRAGMENT, RIPPLES, VERTEX } from './water-shader'

export interface SceneLayout {
  /** The heading whose text the scene draws, filled with water. */
  heading: HTMLElement
  /** An element whose top edge is the waterline. */
  water: HTMLElement
}

interface Fish {
  x: number
  y: number
  vx: number
  vy: number
  facing: number
}

const NIGHT_SECONDS = 1.8
const BACKDROP_FRAME_MS = 30 // Just under two screen refreshes: about 30 frames a second.
const QUALITY_STEPS = [1, 0.75, 0.55]

/** Draws the sea on one canvas that stays fixed.
 *
 * With a layout, the page scrolls past it and dives from the surface to the seabed.
 * Without one it is a backdrop: open water with no letters, which ignores the pointer and
 * draws fewer, softer frames, because people work in front of it for a long time.
 */
export class WaterScene {
  private readonly gl: WebGLRenderingContext
  private readonly program: WebGLProgram
  private readonly uniforms = new Map<string, WebGLUniformLocation | null>()
  private readonly texture: WebGLTexture | null
  private readonly abort = new AbortController()
  private readonly resizer: ResizeObserver
  private readonly canvas: HTMLCanvasElement
  private readonly layout: SceneLayout | null
  private readonly touch = matchMedia('(pointer: coarse)').matches

  private frame = 0
  private time = 8 // Starts mid-motion, so a still frame looks alive too.
  private last = 0
  private moving = false
  private night = 0
  private nightTarget = 0
  private burst = 0
  private quality = 0
  private slowFrames = 0
  private scale = 1
  private size = { width: 1, height: 1 }
  private lineTop = 0
  private depth = 1
  private textBox = [-2, -2, 1, 1] // Out of sight until there is text.
  private pointer = { x: 0, y: 0, seen: -100 }
  private readonly ripples = new Float32Array(RIPPLES * 4)
  private nextRipple = 0
  private lastRipple = { x: 0, y: 0 }
  private readonly fish: Fish[] = []
  private readonly fishData = new Float32Array(FISH * 4)

  /** Throws if WebGL is unavailable, so the caller can keep its fallback. */
  constructor(canvas: HTMLCanvasElement, layout: SceneLayout | null, onLost: () => void) {
    const gl = canvas.getContext('webgl', {
      alpha: true,
      antialias: false,
      powerPreference: 'low-power',
      failIfMajorPerformanceCaveat: true,
    })
    if (!gl) throw new Error('WebGL is unavailable')
    // Without a graphics chip the processor would draw every frame and slow the whole page.
    // Chrome does not count its own software renderer as a caveat, so look at the name too.
    const info = gl.getExtension('WEBGL_debug_renderer_info')
    const renderer = info ? String(gl.getParameter(info.UNMASKED_RENDERER_WEBGL)) : ''
    if (/swiftshader|llvmpipe|basic render/i.test(renderer)) throw new Error('There is no graphics chip')
    this.gl = gl
    this.canvas = canvas
    this.layout = layout
    this.program = this.link()
    this.texture = gl.createTexture()

    gl.useProgram(this.program)
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer())
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW)
    gl.enableVertexAttribArray(0)
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0)
    gl.disable(gl.BLEND)

    const { signal } = this.abort
    canvas.addEventListener('webglcontextlost', onLost, { signal })
    if (layout) {
      addEventListener('pointermove', this.onPointer, { signal, passive: true })
      addEventListener('pointerdown', this.onPointer, { signal, passive: true })
      addEventListener('scroll', () => this.redraw(), { signal, passive: true })
    }
    document.addEventListener('visibilitychange', () => this.setMoving(this.moving), { signal })

    this.resizer = new ResizeObserver(() => this.measure())
    this.resizer.observe(layout ? document.body : canvas)
    this.measure()
  }

  setMoving(moving: boolean) {
    this.moving = moving
    cancelAnimationFrame(this.frame)
    this.frame = 0
    if (moving && !document.hidden) {
      this.last = performance.now()
      this.frame = requestAnimationFrame(this.tick)
    } else {
      this.redraw()
    }
  }

  setNight(night: boolean, animate: boolean) {
    this.nightTarget = night ? 1 : 0
    if (!animate || !this.moving) this.night = this.nightTarget
    this.redraw()
  }

  destroy() {
    cancelAnimationFrame(this.frame)
    this.abort.abort()
    this.resizer.disconnect()
    this.gl.deleteTexture(this.texture)
    this.gl.deleteProgram(this.program)
  }

  /** Draws one frame when nothing is animating. */
  private redraw() {
    if (this.frame) return
    this.frame = requestAnimationFrame(() => {
      this.frame = 0
      this.draw()
    })
  }

  private readonly tick = (now: number) => {
    const elapsed = now - this.last
    if (!this.layout && elapsed < BACKDROP_FRAME_MS) {
      this.frame = requestAnimationFrame(this.tick)
      return
    }
    this.last = now
    const step = Math.min(elapsed / 1000, 0.05)
    this.time += step

    const change = step / NIGHT_SECONDS
    const gap = this.nightTarget - this.night
    this.night += Math.sign(gap) * Math.min(Math.abs(gap), change)
    this.burst = Math.sin(Math.PI * this.night)

    for (let i = 0; i < RIPPLES; i++) this.ripples[i * 4 + 2] += step
    this.swim(step)
    this.draw()
    this.adapt(elapsed)
    this.frame = this.moving ? requestAnimationFrame(this.tick) : 0
  }

  /** Lowers the resolution on devices that cannot keep up, and in the end holds still. */
  private adapt(elapsed: number) {
    // Very long gaps are the tab or the main thread, not the drawing.
    if (elapsed > 250) return
    this.slowFrames = elapsed > (this.layout ? 21 : 55) ? this.slowFrames + 1 : Math.max(0, this.slowFrames - 0.5)
    if (this.slowFrames <= 24) return
    this.slowFrames = 0
    if (this.quality < QUALITY_STEPS.length - 1) {
      this.quality++
      this.measure()
    } else {
      this.moving = false
    }
  }

  private readonly onPointer = (event: PointerEvent) => {
    const { clientX: x, clientY: y } = event
    this.pointer = { x, y, seen: this.time }
    if (!this.moving || y < this.lineTop - this.scrolled) return
    const travelled = Math.hypot(x - this.lastRipple.x, y - this.lastRipple.y)
    if (event.type === 'pointermove' && travelled < 70) return
    this.lastRipple = { x, y }
    this.ripples.set([x, y, 0, event.type === 'pointerdown' ? 1 : 0.5], this.nextRipple * 4)
    this.nextRipple = (this.nextRipple + 1) % RIPPLES
  }

  /** The first fish heads for the pointer, or wanders. The rest keep loose places behind it. */
  private swim(step: number) {
    const { width, height } = this.size
    const top = Math.max(this.lineTop - this.scrolled, 0) + 90
    const roomy = Math.min(width, 1100)
    const floor = this.lineTop + this.depth - this.scrolled - 220
    const followsPointer = !this.touch && this.time - this.pointer.seen < 5 && this.pointer.y > top - 40

    for (let i = 0; i < FISH; i++) {
      this.fish[i] ??= {
        x: width * 0.24 - 62 * Math.ceil(i / 2),
        y: height * 0.88 + (i % 2 ? -1 : 1) * 20 * Math.ceil(i / 2),
        vx: 0, vy: 0, facing: 1 }
      const fish = this.fish[i]
      const lead = this.fish[0]
      let x: number
      let y: number
      if (i > 0) {
        x = lead.x - lead.facing * (38 + 34 * Math.ceil(i / 2) + (i % 2) * 14) + 10 * Math.sin(this.time * 0.7 + i * 2)
        y = lead.y + (i % 2 ? -1 : 1) * 19 * Math.ceil(i / 2) + 7 * Math.sin(this.time * 0.9 + i * 1.4)
      } else if (followsPointer) {
        x = this.pointer.x - fish.facing * 40
        y = this.pointer.y + 34
      } else {
        x = width / 2 + roomy * 0.46 * Math.sin(this.time * 0.22)
        y = this.layout
          ? height * (0.88 + 0.05 * Math.sin(this.time * 0.37))
          : height * (0.62 + 0.26 * Math.sin(this.time * 0.17))
      }
      const pull = i ? 5 : 1.5
      fish.vx += ((x - fish.x) * pull - fish.vx * 2.6) * step
      fish.vy += ((Math.max(i ? y : Math.min(y, floor), top) - fish.y) * pull - fish.vy * 2.6) * step
      fish.x += fish.vx * step
      fish.y += fish.vy * step
      // Turns over a moment, and only for a real change of direction.
      const wanted = Math.abs(fish.vx) > 9 ? Math.sign(fish.vx) : Math.sign(fish.facing) || 1
      fish.facing += (wanted - fish.facing) * Math.min(1, step * 7)
      const width3d = Math.sign(fish.facing || 1) * Math.max(Math.abs(fish.facing), 0.25)
      this.fishData.set([fish.x, fish.y, 1 / width3d, i ? 11 + (i % 3) * 2 : 21], i * 4)
    }
  }

  private measure() {
    const { canvas, gl, layout } = this
    // The page can be gone already: a last resize arrives while React is leaving it.
    if (layout && !layout.heading.isConnected) return
    this.size = { width: canvas.clientWidth || 1, height: canvas.clientHeight || 1 }
    const sharpness = layout ? Math.min(devicePixelRatio || 1, 1.5) : 1 // Blurred anyway.
    this.scale = sharpness * QUALITY_STEPS[this.quality]
    canvas.width = Math.round(this.size.width * this.scale)
    canvas.height = Math.round(this.size.height * this.scale)
    gl.viewport(0, 0, canvas.width, canvas.height)

    if (layout) {
      this.lineTop = layout.water.getBoundingClientRect().top + scrollY
      this.depth = Math.max(document.documentElement.scrollHeight - this.lineTop, 1)
      this.drawText(layout)
    } else {
      // Just below the surface, with the seabed out of sight.
      this.lineTop = this.size.height * -0.09
      this.depth = this.size.height * 1.5 + 600
    }
    if (!this.fish.length) this.swim(0)
    this.redraw()
  }

  /** Renders the heading into a texture at exactly the place where the page has it. */
  private drawText(layout: SceneLayout) {
    const { gl } = this
    const box = layout.heading.getBoundingClientRect()
    const style = getComputedStyle(layout.heading)
    const fontSize = parseFloat(style.fontSize)
    const pad = fontSize * 0.1
    const sheet = document.createElement('canvas')
    const scale = Math.min(Math.max(this.scale, 1), 2048 / (box.width + pad * 2))
    sheet.width = Math.max(1, Math.round((box.width + pad * 2) * scale))
    sheet.height = Math.max(1, Math.round((box.height + pad * 2) * scale))
    const pen = sheet.getContext('2d')
    if (!pen) return
    pen.scale(scale, scale)
    pen.font = `${style.fontWeight} ${fontSize}px ${style.fontFamily}`
    pen.letterSpacing = style.letterSpacing === 'normal' ? '0px' : style.letterSpacing
    const text = layout.heading.textContent ?? ''
    const { fontBoundingBoxAscent: up, fontBoundingBoxDescent: down } = pen.measureText(text)
    const baseline = pad + (box.height - up - down) / 2 + up
    // The fill goes on top, which hides the seams where a letter's strokes overlap.
    pen.strokeStyle = '#0f0'
    pen.lineWidth = Math.max(2.6, fontSize * 0.013)
    pen.lineJoin = 'round'
    pen.strokeText(text, pad, baseline)
    pen.fillStyle = '#f00'
    pen.fillText(text, pad, baseline)

    this.textBox = [box.left - pad, box.top + scrollY - pad, box.width + pad * 2, box.height + pad * 2]
    gl.bindTexture(gl.TEXTURE_2D, this.texture)
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, sheet)
    for (const [key, value] of [
      [gl.TEXTURE_MIN_FILTER, gl.LINEAR],
      [gl.TEXTURE_MAG_FILTER, gl.LINEAR],
      [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE],
      [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE],
    ]) {
      gl.texParameteri(gl.TEXTURE_2D, key, value)
    }
  }

  private draw() {
    const { gl } = this
    const { width, height } = this.size
    const [x, y, w, h] = this.textBox
    gl.uniform2f(this.at('uSize'), width, height)
    gl.uniform1f(this.at('uScale'), this.scale)
    gl.uniform1f(this.at('uTime'), this.time)
    gl.uniform1f(this.at('uNight'), this.night * this.night * (3 - 2 * this.night))
    gl.uniform1f(this.at('uBurst'), this.moving ? this.burst : 0)
    gl.uniform1f(this.at('uLine'), this.lineTop - this.scrolled)
    gl.uniform1f(this.at('uDepth'), this.depth)
    gl.uniform1f(this.at('uFloor'), this.lineTop + this.depth - this.scrolled - 120)
    gl.uniform4f(this.at('uTextBox'), x, y - this.scrolled, w, h)
    gl.uniform4fv(this.at('uRipples'), this.ripples)
    gl.uniform4fv(this.at('uFish'), this.fishData)
    gl.drawArrays(gl.TRIANGLES, 0, 3)
  }

  private get scrolled() {
    return this.layout ? scrollY : 0
  }

  private at(name: string) {
    if (!this.uniforms.has(name)) {
      this.uniforms.set(name, this.gl.getUniformLocation(this.program, name))
    }
    return this.uniforms.get(name) ?? null
  }

  private link() {
    const { gl } = this
    const program = gl.createProgram()
    for (const [type, source] of [
      [gl.VERTEX_SHADER, VERTEX],
      [gl.FRAGMENT_SHADER, FRAGMENT],
    ] as const) {
      const shader = gl.createShader(type)
      if (!shader) throw new Error('WebGL could not create a shader')
      gl.shaderSource(shader, source)
      gl.compileShader(shader)
      gl.attachShader(program, shader)
      if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
        throw new Error(gl.getShaderInfoLog(shader) ?? 'A shader failed to compile')
      }
    }
    gl.bindAttribLocation(program, 0, 'a')
    gl.linkProgram(program)
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
      throw new Error(gl.getProgramInfoLog(program) ?? 'The shaders failed to link')
    }
    return program
  }
}
