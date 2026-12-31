const RINGS = [
  { radius: 3.5, dots: 6 },
  { radius: 7, dots: 11 },
  { radius: 10.5, dots: 16 },
]

/** Names the agent. It becomes a chooser once there is a second one to choose. */
export function AgentPill() {
  return (
    <div className="grid justify-items-center gap-2">
      <p className="iridescent flex min-h-11 items-center gap-3 rounded-full py-1.5 pr-5 pl-2 text-sm font-medium text-white">
        <svg aria-hidden viewBox="-13 -13 26 26" className="orb size-8 fill-white">
          <circle r="1.3" />
          {RINGS.map(({ radius, dots }) =>
            Array.from({ length: dots }, (_, i) => (
              <circle
                key={`${radius}-${i}`}
                r={1.35 - radius * 0.06}
                transform={`rotate(${(i * 360) / dots + radius * 9}) translate(${radius})`}
              />
            )),
          )}
        </svg>
        FINGO agent
      </p>
      <p className="rounded-full bg-ink/70 px-2.5 py-1 font-mono text-xs text-white">agent/fingo</p>
    </div>
  )
}
