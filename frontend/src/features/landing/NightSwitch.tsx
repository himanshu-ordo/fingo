const PLANKTON = Array.from({ length: 9 }, (_, i) => i * 40)

/** The moon slides across the sun. Night is the moment of full eclipse. */
export function NightSwitch({ night, onChange }: { night: boolean; onChange: (night: boolean) => void }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={night}
      aria-label="Night mode"
      onClick={() => onChange(!night)}
      className="eclipse relative h-11 w-20 rounded-full"
    >
      <svg aria-hidden viewBox="0 0 80 44" className="absolute inset-0 size-full overflow-visible">
        <defs>
          <radialGradient id="corona">
            <stop offset=".5" stopColor="#8fe9ff" stopOpacity=".95" />
            <stop offset="1" stopColor="#a58bff" stopOpacity="0" />
          </radialGradient>
          <clipPath id="moon-disc">
            <circle r="11" />
          </clipPath>
        </defs>
        <circle className="eclipse-corona" cx="26" cy="22" r="20" fill="url(#corona)" />
        <g className="eclipse-sun">
          <circle cx="26" cy="22" r="10.5" fill="#f7b545" />
          <circle cx="23" cy="19" r="5" fill="#fbd98b" />
        </g>
        <g className="eclipse-swirl">
          {PLANKTON.map((angle, i) => (
            <circle
              key={angle}
              r={i % 3 ? 0.9 : 1.4}
              fill={i % 2 ? '#8fe9ff' : '#c9b6ff'}
              transform={`rotate(${angle}) translate(${15 + (i % 3) * 3})`}
            />
          ))}
        </g>
        <g className="eclipse-moon">
          <circle r="11" fill="#d3d6e4" />
          <g clipPath="url(#moon-disc)" fill="#adb2c9">
            <circle cx="-4" cy="-3" r="3.2" />
            <circle cx="4.5" cy="3" r="2.4" />
            <circle cx="-2" cy="6" r="1.6" />
            <circle cx="4" cy="-6" r="1.3" />
            <path d="M3-12a13 13 0 0 1 0 24 15 15 0 0 0 0-24z" fill="#8e94b3" opacity=".6" />
          </g>
        </g>
      </svg>
    </button>
  )
}
