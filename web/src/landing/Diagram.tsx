/** The real pipeline as a small vertical drawing. Static SVG, no image, readable at 320 px. */
interface Node {
  title: string
  sub: string
  gate?: boolean
}

const NODES: Node[] = [
  { title: 'Funding call', sub: 'text, web address or PDF' },
  { title: 'Extract · 2 models', sub: 'each reads the call alone' },
  { title: 'Quote check · code', sub: 'dropped if not in the call' },
  { title: 'Match · 1 model', sub: 'a verdict must cite a fact' },
  { title: 'Checkpoint 1 · you', sub: 'apply or not, with a reason', gate: true },
  { title: 'Draft · 1 model', sub: 'sees only your facts' },
  { title: 'Claim check · code', sub: 'flags what your facts lack' },
  { title: 'Checkpoint 2 · you', sub: 'approve, edit or reject', gate: true },
  { title: 'Export', sub: 'answers, checklist, decision log' },
]

const W = 320
const X = 20
const NW = 280
const NH = 48
const GAP = 16
const H = NODES.length * (NH + GAP) - GAP + 4

export function Diagram() {
  return (
    <svg
      viewBox={`0 0 ${W} ${H}`}
      role="img"
      aria-labelledby="diagram-title diagram-desc"
      className="mx-auto block h-auto w-full max-w-[22rem]"
    >
      <title id="diagram-title">How FundFit works, step by step</title>
      <desc id="diagram-desc">
        The call goes to two models that extract requirements, then code checks every quote. One model matches
        each requirement with the founder's facts. Checkpoint 1: the founder decides whether to apply. One model drafts
        answers from the facts, then code checks them. Checkpoint 2: the founder approves, edits or rejects each answer.
        The export holds the answers, a checklist and the decision log.
      </desc>
      <defs>
        <marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto">
          <path d="M0 1 L9 5 L0 9 z" className="fill-text-2" />
        </marker>
      </defs>
      {NODES.map((n, i) => {
        const y = 2 + i * (NH + GAP)
        return (
          <g key={n.title}>
            {i > 0 && (
              <line
                x1={W / 2}
                y1={y - GAP}
                x2={W / 2}
                y2={y - 1}
                className="stroke-text-2"
                strokeWidth={2}
                markerEnd="url(#arrow)"
              />
            )}
            <rect
              x={X}
              y={y}
              width={NW}
              height={NH}
              rx={n.gate ? 24 : 10}
              className={n.gate ? 'fill-mark-high stroke-accent-soft' : 'fill-card stroke-border'}
              strokeWidth={n.gate ? 3 : 2}
            />
            <text x={X + 16} y={y + 20} className="fill-text" fontSize={15} fontWeight={600}>
              {n.title}
            </text>
            <text x={X + 16} y={y + 38} className="fill-text-2" fontSize={13}>
              {n.sub}
            </text>
            {n.gate && (
              <g aria-hidden="true" className="fill-none stroke-accent-soft" strokeWidth={2} strokeLinecap="round">
                <rect x={X + NW - 34} y={y + 21} width={16} height={12} rx={2} className="fill-accent-soft" />
                <path d={`M${X + NW - 31} ${y + 21} v-4 a5 5 0 0 1 10 0 v4`} />
              </g>
            )}
          </g>
        )
      })}
    </svg>
  )
}
