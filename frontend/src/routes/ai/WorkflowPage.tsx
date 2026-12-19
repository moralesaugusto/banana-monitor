import '@xyflow/react/dist/style.css'
import {
  Background,
  BaseEdge,
  Controls,
  type Edge,
  type EdgeProps,
  getBezierPath,
  getSmoothStepPath,
  Handle,
  MarkerType,
  type Node,
  type NodeProps,
  Position,
  ReactFlow,
  type ReactFlowInstance,
  useNodesState,
} from '@xyflow/react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import {
  type Agent,
  type AgentActivity,
  type AgentStateName,
  type AiStatus,
  agentLabel,
  useAgentControl,
  useAgents,
  useAiRun,
  useAiStatus,
  useBusEvents,
  useMessages,
  useUpdateAgentWorkflow,
  useUpdateSchedule,
} from '../../api/aiMode'
import { PageHeader } from '../../components/PageHeader'
import { useOverviewProblems } from '../../api/overview'
import { EXAMPLE_RUN } from '../../content/exampleRun'
import { formatDuration, formatPause } from '../../lib/format'
import { caption, describeStep, lastChange, MOVING_MS, PLATFORM, replayTimeline, type Stage, stageAt, stageEvents } from '../../lib/stage'
import { useNarrow } from '../../lib/useNarrow'
import { workflowEdges } from '../../lib/workflow'
import { RunStatusPanel, StateBadge } from './AgentStatus'

const COLUMN = 405
const ROW = 250

// On a phone the boxes stand in one column. Their heights are fixed, so the column is known before it is drawn.
const PHONE_GAP = 32
const PHONE_HEIGHT = { shown: 116, agent: 208, platform: 276 }
/** Space right of the column, for the arrows that skip a box. */
const PHONE_LANES = 52
/** Space left of the column. */
const PHONE_LEFT = 10
/** The width of a box, w-72. */
const NODE_WIDTH = 288

const ACTIVITY_LABEL: Record<Exclude<AgentActivity, null>, string> = {
  llm: 'Asking the model what to do next',
  tool: 'Running its tools',
  held: 'Waiting for your approval',
}

interface AgentNodeData extends Record<string, unknown> {
  agent: Agent
  state: AgentStateName
  queued: number
  aiEnabled: boolean
  /** What it is doing right now, when it is working. */
  doing: string | null
  /** What it did in the last run, shown while nothing runs. */
  did: string | null
  toolCalls: number
  /** On the big screen and in a replay the switches are left out. */
  showOnly: boolean
  narrow: boolean
}

interface PlatformNodeData extends Record<string, unknown> {
  status: AiStatus
  doing: string | null
  did: string | null
  showOnly: boolean
  narrow: boolean
}

type FlowNode = Node<AgentNodeData, 'agent'> | Node<PlatformNodeData, 'platform'>

const NODE = 'w-72 rounded-card border transition-colors duration-300'
/** Equal boxes when nothing in them can be clicked. */
const NODE_SHOWN = 'h-46'
const NODE_IDLE = 'border-line-strong bg-surface text-fg'
const NODE_WORKING = 'border-banana bg-banana text-on-banana'

/** Where arrows arrive and leave: the sides, or on a phone top and bottom, and the right side to skip a box. */
function Handles({ narrow, target = true }: { narrow: boolean; target?: boolean }) {
  if (!narrow) {
    return (
      <>
        {target && <Handle type="target" position={Position.Left} />}
        <Handle type="source" position={Position.Right} />
      </>
    )
  }
  return (
    <>
      {target && <Handle className="opacity-0" type="target" id="next" position={Position.Top} />}
      {target && <Handle className="opacity-0" type="target" id="skip" position={Position.Right} style={{ top: '35%' }} />}
      <Handle className="opacity-0" type="source" id="next" position={Position.Bottom} />
      <Handle className="opacity-0" type="source" id="skip" position={Position.Right} style={{ top: '65%' }} />
    </>
  )
}

/** What the agent is doing, or did: two lines are always reserved so the boxes keep their size. */
function Activity({ doing, did }: { doing: string | null; did: string | null }) {
  return (
    <p
      className={`mt-2 line-clamp-2 min-h-10 break-words text-sm leading-5 ${doing ? 'font-medium' : 'text-fg-muted'}`}
      data-testid="agent-activity"
    >
      {doing ?? did}
    </p>
  )
}

const buttonClasses = 'nodrag rounded-control border px-2 py-1 text-xs font-medium disabled:opacity-50'

function AgentNode({ data }: NodeProps<Node<AgentNodeData, 'agent'>>) {
  const { agent, state, queued, aiEnabled, doing, did, toolCalls, showOnly, narrow } = data
  const update = useUpdateAgentWorkflow()
  const control = useAgentControl()
  const navigate = useNavigate()
  const running = state === 'working' || state === 'waiting' || state === 'paused'
  return (
    <div
      style={narrow ? { height: showOnly ? PHONE_HEIGHT.shown : PHONE_HEIGHT.agent } : undefined}
      className={`${NODE} ${narrow && showOnly ? 'p-3' : 'p-4'} ${showOnly && !narrow ? NODE_SHOWN : ''} ${doing ? NODE_WORKING : agent.enabled ? NODE_IDLE : `${NODE_IDLE} border-dashed opacity-60`}`}
    >
      <Handles narrow={narrow} />
      <div className="flex items-start justify-between gap-2">
        <div
          className="nodrag min-w-0 cursor-pointer"
          role="button"
          tabIndex={0}
          title={`Edit ${agentLabel(agent)}`}
          onClick={() => navigate(`/ai/agents/${agent.name}/edit`)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' || e.key === ' ') navigate(`/ai/agents/${agent.name}/edit`)
          }}
        >
          <div className={`font-semibold leading-snug hover:underline ${narrow && showOnly ? 'line-clamp-2 text-sm' : 'text-base'}`}>{agentLabel(agent)}</div>
          {!(narrow && showOnly) && (
            <div className={`mt-0.5 line-clamp-2 text-xs ${doing ? '' : 'text-fg-muted'}`}>{agent.role || 'No role set'}</div>
          )}
        </div>
        {!showOnly && <label
          className="nodrag flex shrink-0 cursor-pointer items-center gap-1 text-xs"
          title="Inactive agents take no part in runs."
          onClick={(e) => e.stopPropagation()}
        >
          <input
            type="checkbox"
            role="switch"
            aria-label={`${agentLabel(agent)} active`}
            checked={agent.enabled}
            disabled={update.isPending || running}
            onChange={(e) => update.mutate({ id: agent.id, enabled: e.target.checked })}
          />
          Active
        </label>}
      </div>
      <Activity doing={doing} did={did} />
      {showOnly ? (
        toolCalls > 0 && !narrow && (
          <p className={`mt-2 text-xs ${doing ? '' : 'text-fg-muted'}`}>
            {toolCalls} tool call{toolCalls === 1 ? '' : 's'}
          </p>
        )
      ) : (
      <div className="mt-2 flex items-center justify-between gap-2">
        {doing ? <span className="text-xs">{queued > 0 ? `${queued} more waiting` : 'Working'}</span> : <StateBadge state={state} queued={queued} />}
        {running ? (
          <button
            type="button"
            className={`${buttonClasses} ${doing ? 'border-on-banana/40 hover:bg-on-banana/10' : 'border-red-500/50 text-red-600 hover:bg-red-500/10'}`}
            disabled={control.stop.isPending}
            onClick={(e) => {
              e.stopPropagation()
              control.stop.mutate(agent.id)
            }}
          >
            Stop
          </button>
        ) : (
          <button
            type="button"
            className={`${buttonClasses} border-emerald-500/50 text-emerald-700 hover:bg-emerald-500/10 dark:text-emerald-400`}
            disabled={!agent.enabled || !aiEnabled || control.start.isPending}
            title={aiEnabled ? 'Run this agent on its own' : 'AI Mode is switched off (Settings > AI).'}
            onClick={(e) => {
              e.stopPropagation()
              control.start.mutate({ agentId: agent.id })
            }}
          >
            Run
          </button>
        )}
      </div>
      )}
      {(control.start.isError || control.stop.isError) && (
        <p className="mt-1 text-xs text-red-600">{(control.start.error ?? control.stop.error)?.message}</p>
      )}
    </div>
  )
}

function PlatformNode({ data }: NodeProps<Node<PlatformNodeData, 'platform'>>) {
  const { doing, did, showOnly, narrow } = data
  const { schedule } = data.status
  const update = useUpdateSchedule()
  const [invalid, setInvalid] = useState(false)
  return (
    <div
      style={narrow ? { height: showOnly ? PHONE_HEIGHT.shown : PHONE_HEIGHT.platform } : undefined}
      className={`${NODE} ${narrow && showOnly ? 'p-3' : 'p-4'} ${showOnly && !narrow ? NODE_SHOWN : ''} ${doing ? NODE_WORKING : NODE_IDLE}`}
    >
      <div className={`font-semibold leading-snug ${narrow && showOnly ? 'text-sm' : 'text-base'}`}>Banana</div>
      {!(narrow && showOnly) && (
        <div className={`mt-0.5 text-xs ${doing ? '' : 'text-fg-muted'}`}>
          Starts the run and reads what it can read exactly, without a model
        </div>
      )}
      <Activity doing={doing} did={did} />
      <Handles narrow={narrow} target={false} />
      {showOnly ? null : (
      <div className="mt-2 border-t border-current/15 pt-2">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium">Repeat the run</span>
        <label className="nodrag flex cursor-pointer items-center gap-1 text-xs">
          <input
            type="checkbox"
            role="switch"
            aria-label="Loop on"
            checked={schedule.schedule_enabled}
            disabled={update.isPending}
            onChange={(e) => update.mutate({ schedule_enabled: e.target.checked })}
          />
          On
        </label>
      </div>
      <label className="nodrag mt-2 flex items-center gap-2 text-xs">
        Pause (s)
        <input
          type="number"
          min={30}
          max={604800}
          className="w-24 rounded-control border border-line bg-surface px-2 py-1 text-xs"
          key={schedule.schedule_interval_seconds}
          defaultValue={schedule.schedule_interval_seconds}
          aria-label="Pause between runs in seconds"
          onBlur={(e) => {
            const seconds = Number(e.target.value)
            const valid = Number.isInteger(seconds) && seconds >= 30 && seconds <= 604800
            setInvalid(!valid)
            if (valid && seconds !== schedule.schedule_interval_seconds) update.mutate({ schedule_interval_seconds: seconds })
          }}
        />
      </label>
      {invalid && <p className="mt-1 text-xs text-red-600">30 to 604800 seconds</p>}
      {update.isError && <p className="mt-1 text-xs text-red-600">{update.error.message}</p>}
      <p className="mt-1 text-xs opacity-75">
        {!schedule.schedule_enabled
          ? 'Off: agents only run when you start them.'
          : schedule.next_run_at
            ? `Next run at ${new Date(schedule.next_run_at).toLocaleTimeString()}, ${formatPause(schedule.schedule_interval_seconds)} after the last one.`
            : 'A run is in progress.'}
      </p>
      </div>
      )}
    </div>
  )
}

/** An arrow between two agents. A message is a yellow dot that travels along it once. */
function MessageEdge({ sourceX, sourceY, targetX, targetY, sourcePosition, targetPosition, markerEnd, style, label, labelStyle, labelBgStyle, data }: EdgeProps) {
  const ends = { sourceX, sourceY, targetX, targetY, sourcePosition, targetPosition }
  const lane = data?.lane as number | undefined
  const [path, labelX, labelY] = lane === undefined ? getBezierPath(ends) : getSmoothStepPath({ ...ends, offset: lane })
  const message = data?.message as number | undefined
  return (
    <>
      <BaseEdge path={path} markerEnd={markerEnd} style={style} label={label} labelX={labelX} labelY={labelY} labelStyle={labelStyle} labelBgStyle={labelBgStyle} />
      {message !== undefined && (
        <circle
          key={message}
          r={9}
          className="stage-message fill-banana stroke-on-banana"
          style={{ offsetPath: `path("${path}")`, animationDuration: `${MOVING_MS}ms` }}
          data-testid="moving-message"
        />
      )}
    </>
  )
}

const nodeTypes = { agent: AgentNode, platform: PlatformNode }
const edgeTypes = { message: MessageEdge }

/** Left to right by who waits for whom: an agent stands one column after the last agent it hears from, so the
 * reporter comes after the inspectors. Each column is centred; agents outside the flow go below the start. */
export function defaultPositions(agents: Agent[], entry: string, edges: { from: string; to: string }[]) {
  const column = new Map<string, number>()
  const visit = (name: string, depth: number, path: string[]) => {
    if (path.includes(name)) return // agents may answer each other
    if (depth > (column.get(name) ?? 0)) column.set(name, depth)
    for (const e of edges) if (e.from === name) visit(e.to, depth + 1, [...path, name])
  }
  visit(entry, 1, [])
  const positions = new Map<string, { x: number; y: number }>([[PLATFORM, { x: 0, y: 0 }]])
  for (const c of new Set(column.values())) {
    const members = agents.filter((a) => column.get(a.name) === c)
    members.forEach((a, row) => positions.set(a.name, { x: c * COLUMN, y: (row - (members.length - 1) / 2) * ROW * 1.2 }))
  }
  agents
    .filter((a) => !column.has(a.name))
    .forEach((a, row) => positions.set(a.name, { x: 0, y: (row + 1) * ROW + 40 }))
  return positions
}

/** One column for a phone, in the order the agents hear from each other; those outside the flow come last. */
export function phoneOrder(agents: Agent[], entry: string, edges: { from: string; to: string }[]): string[] {
  const at = defaultPositions(agents, entry, edges)
  const inFlow = (name: string) => name === entry || edges.some((e) => e.to === name)
  const names = agents.map((a) => a.name)
  const flow = names.filter(inFlow).sort((a, b) => at.get(a)!.x - at.get(b)!.x || at.get(a)!.y - at.get(b)!.y)
  return [PLATFORM, ...flow, ...names.filter((name) => !inFlow(name))]
}

/** The last finished run, or the invented example, on a short clock. A run is loaded only when asked for. */
function useReplay(runId: number | undefined, startWithExample: boolean) {
  const [playingWhat, setPlayingWhat] = useState<'run' | 'example' | null>(startWithExample ? 'example' : null)
  const [now, setNow] = useState(0)
  const on = playingWhat !== null
  const example = playingWhat === 'example'
  const asked = playingWhat === 'run' ? runId : undefined
  const { data: loadedRun, error: runError } = useAiRun(asked)
  const { data: loadedMessages, error: messagesError } = useMessages(asked)
  const run = example ? EXAMPLE_RUN : loadedRun
  const messages = example ? EXAMPLE_RUN.messages : loadedMessages
  const timeline = useMemo(
    () => (on && run && messages ? replayTimeline(stageEvents(run.steps, messages)) : null),
    [on, run, messages],
  )
  const playing = timeline !== null && now < timeline.length
  useEffect(() => {
    if (!playing) return
    let last = performance.now()
    const id = setInterval(() => {
      const t = performance.now()
      const passed = t - last
      last = t
      setNow((n) => n + passed)
    }, 100)
    return () => clearInterval(id)
  }, [playing])
  return {
    on,
    example,
    run,
    timeline,
    now,
    error: runError ?? messagesError,
    seek: setNow,
    start: (what: 'run' | 'example') => {
      setNow(0)
      setPlayingWhat(what)
    },
    stop: () => setPlayingWhat(null),
  }
}

/** Full screen is the browser's own; Escape leaves it, so the state follows the browser. */
function useFullScreen() {
  const ref = useRef<HTMLDivElement>(null)
  const [full, setFull] = useState(false)
  useEffect(() => {
    const follow = () => setFull(document.fullscreenElement !== null && document.fullscreenElement === ref.current)
    document.addEventListener('fullscreenchange', follow)
    return () => document.removeEventListener('fullscreenchange', follow)
  }, [])
  // An iPhone has no full screen for a part of a page.
  const possible = 'requestFullscreen' in document.documentElement
  const toggle = () => (full ? document.exitFullscreen() : ref.current?.requestFullscreen())
  return { ref, full, possible, toggle }
}

const stageButton =
  'rounded-control border border-line-strong bg-surface px-3 py-1.5 text-sm font-medium text-fg hover:bg-fg-subtle/10 disabled:opacity-50'

export function WorkflowPage() {
  useBusEvents()
  const { list } = useAgents()
  const { data: status } = useAiStatus()
  const { data: liveMessages } = useMessages(status?.run?.id)
  const { data: overview } = useOverviewProblems()
  const update = useUpdateAgentWorkflow()
  const { ref, full, possible, toggle } = useFullScreen()
  const narrow = useNarrow()
  const drawnNarrow = useRef(narrow)
  const lastRun = status?.run ? undefined : status?.last_run
  const [searchParams] = useSearchParams()
  const replay = useReplay(lastRun?.id, searchParams.has('example'))
  const replaying = replay.on && !status?.run
  const agents = useMemo(() => list.data ?? [], [list.data])
  const [nodes, setNodes, onNodesChange] = useNodesState<FlowNode>([])
  const [flow, setFlow] = useState<ReactFlowInstance<FlowNode> | null>(null)
  const edgeSpecs = useMemo(() => workflowEdges(agents), [agents])
  const label = useCallback(
    (name: string) => {
      const agent = agents.find((a) => a.name === name)
      return agent ? agentLabel(agent) : name === PLATFORM ? 'Banana' : name
    },
    [agents],
  )

  const moment = replay.timeline ? lastChange(replay.timeline.events, replay.now) : 0
  const stage: Stage = useMemo(() => {
    if (replaying) return stageAt(replay.timeline?.events ?? [], moment)
    if (!status?.run) return { doing: {}, toolCalls: {}, moving: [], lastMessage: null }
    // Live, the newest message is the one on its way; the server's clock may differ from this one.
    const { lastMessage } = stageAt(stageEvents([], liveMessages ?? []), Infinity)
    const newest = Math.max(0, ...(liveMessages ?? []).map((m) => m.id))
    const moving = lastMessage ? lastMessage.to.map((to) => ({ id: newest, from: lastMessage.from, to })) : []
    const doing: Record<string, string> = {}
    for (const a of status.agents) {
      if (a.state !== 'working') continue
      doing[a.name] = a.doing
        ? describeStep({ kind: 'tool', name: a.doing.tool, request: a.doing.request })
        : a.activity
          ? ACTIVITY_LABEL[a.activity]
          : 'Reading a message'
    }
    // Banana reads its facts before the first message goes out.
    if (liveMessages?.length === 0) doing[PLATFORM] = 'Reading the hosts it can log in to'
    return { doing, toolCalls: {}, moving, lastMessage }
  }, [replaying, replay.timeline, moment, liveMessages, status])

  const showOnly = full || replaying
  const entry = status?.schedule.schedule_entry_agent
  const phone = useMemo(() => {
    if (!narrow || entry === undefined) return null
    const connected = new Set([PLATFORM, entry, ...edgeSpecs.flatMap((e) => [e.from, e.to])])
    const order = phoneOrder(agents, entry, edgeSpecs).filter((name) => !showOnly || connected.has(name))
    const top = new Map<string, number>()
    let y = 0
    for (const name of order) {
      top.set(name, y)
      y += PHONE_GAP + (showOnly ? PHONE_HEIGHT.shown : name === PLATFORM ? PHONE_HEIGHT.platform : PHONE_HEIGHT.agent)
    }
    return { order, top, height: y - PHONE_GAP }
  }, [narrow, entry, agents, edgeSpecs, showOnly])

  useEffect(() => {
    if (!status || agents.length === 0) return // the view is fitted once, to the first nodes drawn
    const defaults = defaultPositions(agents, status.schedule.schedule_entry_agent, edgeSpecs)
    const idle = !status.run && !replaying
    const connected = new Set([status.schedule.schedule_entry_agent, ...edgeSpecs.flatMap((e) => [e.from, e.to])])
    const did = (name: string) => (idle ? (overview?.agents.find((a) => a.name === name)?.did ?? null) : null)
    const turned = drawnNarrow.current !== narrow
    drawnNarrow.current = narrow
    const ends = narrow
      ? { sourcePosition: Position.Bottom, targetPosition: Position.Top }
      : { sourcePosition: Position.Right, targetPosition: Position.Left }
    const place = (name: string, wide: { x: number; y: number }) =>
      phone ? { x: 0, y: phone.top.get(name) ?? 0 } : wide
    setNodes((previous) => {
      // Each box keeps its measured size; without it React Flow draws the box and its arrows from scratch.
      const old = new Map(turned ? [] : previous.map((n) => [n.id, n]))
      const built: FlowNode[] = agents.map((agent) => {
        const live = status.agents.find((s) => s.name === agent.name)
        const saved = agent.workflow_x != null && agent.workflow_y != null ? { x: agent.workflow_x, y: agent.workflow_y } : null
        return {
          measured: old.get(agent.name)?.measured,
          id: agent.name,
          type: 'agent',
          // Nobody talks to it, so there is nothing to show.
          hidden: showOnly && !connected.has(agent.name),
          ...ends,
          position: place(agent.name, old.get(agent.name)?.position ?? saved ?? defaults.get(agent.name) ?? { x: 0, y: 0 }),
          data: {
            agent,
            state: live?.state ?? 'stopped',
            queued: live?.queued ?? 0,
            aiEnabled: status.ai_enabled,
            doing: stage.doing[agent.name] ?? null,
            did: did(agent.name),
            toolCalls: stage.toolCalls[agent.name] ?? 0,
            showOnly,
            narrow,
          },
        }
      })
      built.push({
        measured: old.get(PLATFORM)?.measured,
        id: PLATFORM,
        type: 'platform',
        ...ends,
        position: place(PLATFORM, old.get(PLATFORM)?.position ?? { x: 0, y: 0 }),
        data: { status, doing: stage.doing[PLATFORM] ?? null, did: did(PLATFORM), showOnly, narrow },
      })
      return built
    })
  }, [agents, status, edgeSpecs, setNodes, stage, overview, replaying, showOnly, narrow, phone])

  // The boxes change size with their switches, and the canvas with the screen.
  useEffect(() => {
    if (!flow) return
    const view = phone
      ? { padding: { left: `${PHONE_LEFT}px`, right: `${PHONE_LANES}px`, y: '16px' } as const, maxZoom: 1 }
      : { padding: 0.12, duration: 300 }
    const id = setTimeout(() => flow.fitView(view), 150)
    return () => clearTimeout(id)
  }, [flow, full, showOnly, phone])

  const edges: Edge[] = useMemo(() => {
    const enabled = new Set(agents.filter((a) => a.enabled).map((a) => a.name))
    const specs = edgeSpecs.map((e) => ({ ...e, active: enabled.has(e.from) && enabled.has(e.to) }))
    if (status) {
      specs.push({ from: PLATFORM, to: status.schedule.schedule_entry_agent, topic: '', active: true })
    }
    const isNext = (e: { from: string; to: string }) =>
      phone !== null && phone.order.indexOf(e.to) === phone.order.indexOf(e.from) + 1
    const skips = specs.filter((e) => !isNext(e))
    return specs.map((e) => {
      const end = phone ? (isNext(e) ? 'next' : 'skip') : undefined
      const message = stage.moving.find((m) => m.from === e.from && m.to === e.to)?.id
      return {
        id: `${e.from}>${e.to}`,
        type: 'message',
        source: e.from,
        target: e.to,
        sourceHandle: end,
        targetHandle: end,
        label: showOnly || phone ? undefined : e.topic || undefined,
        // Each arrow that skips a box gets its own lane, so two of them never look like one.
        data: { message, lane: end === 'skip' ? 10 + skips.indexOf(e) * Math.min(14, 32 / skips.length) : undefined },
        markerEnd: { type: MarkerType.ArrowClosed },
        style: {
          stroke: message === undefined ? 'var(--color-fg-subtle)' : 'var(--color-banana)',
          strokeWidth: message === undefined ? 1.5 : 3,
          strokeDasharray: e.active ? undefined : '4 4',
          opacity: e.active ? 1 : 0.4,
        },
        labelStyle: { fontSize: 11, fill: 'var(--color-fg-muted)' },
        labelBgStyle: { fill: 'var(--color-surface)' },
      }
    })
  }, [agents, edgeSpecs, status, stage, showOnly, phone])

  const replayOver = replay.timeline !== null && replay.now >= replay.timeline.length
  const said = caption(stage, label)
  let line = 'Nothing is running. Start a run above, or replay the last one.'
  if (replaying) {
    if (replay.error) line = `The run could not be loaded: ${replay.error.message}`
    else if (!replay.timeline) line = 'Loading the run…'
    else line = replayOver ? ((replay.example ? EXAMPLE_RUN.result : lastRun?.result) ?? 'The run ended.') : said
  } else if (status?.run) line = status.run.paused ? 'The run is paused.' : said || 'The run is starting.'
  else if (!lastRun) line = 'Nothing has run yet. Watch an example, or start a run above.'

  return (
    <div>
      <PageHeader
        actions={<Link className="text-sm text-accent-strong hover:underline" to="/ai/bus">Message routing</Link>}
        title="AI Workflow"
        description={`Each box is an agent, and turns yellow while it works. Arrows show who hears from whom: when an agent finishes, its answer travels to the next ones and wakes them up.${narrow ? '' : ' Drag the boxes to arrange them.'}`}
      />
      <RunStatusPanel />
      <div
        ref={ref}
        className={`mt-4 @container flex flex-col overflow-clip bg-canvas ${full ? 'h-full' : `rounded-card border border-line ${narrow ? '' : 'h-[min(78vh,46rem)] min-h-[28rem]'}`}`}
        data-testid="workflow-canvas"
      >
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 px-5 pt-4">
          <p className={full ? 'text-2xl font-semibold' : 'font-semibold'}>
            {replaying
              ? replay.example
                ? 'Example run'
                : `Replay of run #${lastRun?.id}`
              : status?.run
                ? `Run #${status.run.id}, live`
                : 'Your agents'}
            {replaying && replay.run?.finished_at && (
              <span className="block text-sm font-normal text-fg-muted">
                {replay.example && 'The network and what they find are invented. '}It took {formatDuration(new Date(replay.run.finished_at).getTime() - new Date(replay.run.started_at).getTime())}; waiting times are shortened.
              </span>
            )}
          </p>
          <div className="flex flex-wrap gap-2">
            {replaying ? (
              <button
                type="button"
                className={stageButton}
                onClick={replayOver ? () => replay.start(replay.example ? 'example' : 'run') : replay.stop}
              >
                {replayOver ? 'Replay again' : 'Stop the replay'}
              </button>
            ) : (
              status &&
              !status.run && (
                <button type="button" className={stageButton} onClick={() => replay.start(lastRun?.finished_at ? 'run' : 'example')}>
                  {lastRun?.finished_at ? 'Replay the last run' : 'Watch an example'}
                </button>
              )
            )}
            {replaying && replay.example && replayOver && (
              <Link className={stageButton} to="/reports?example=1">
                Read its report
              </Link>
            )}
            {replaying && replayOver && (
              <button type="button" className={stageButton} onClick={replay.stop}>
                Close the replay
              </button>
            )}
            {possible && (
              <button type="button" className={stageButton} onClick={toggle}>
                {full ? 'Leave full screen' : 'Full screen'}
              </button>
            )}
          </div>
        </div>
        {/* The column shrinks on a screen too small for a full box, and the canvas with it. */}
        <div
          className="min-h-0 flex-1"
          style={
            phone && !full
              ? { flex: 'none', height: `calc(min(${phone.height}px, (100cqw - ${PHONE_LEFT + PHONE_LANES}px) * ${phone.height / NODE_WIDTH}) + 32px)` }
              : undefined
          }
        >
          <ReactFlow
            className={narrow ? 'workflow-phone' : undefined}
            nodes={nodes}
            edges={edges}
            nodeTypes={nodeTypes}
            edgeTypes={edgeTypes}
            onInit={setFlow}
            onNodesChange={onNodesChange}
            onNodeDragStop={(_, node) => {
              const agent = agents.find((a) => a.name === node.id)
              if (agent) update.mutate({ id: agent.id, workflow_x: node.position.x, workflow_y: node.position.y })
            }}
            nodesConnectable={false}
            // On a phone a finger on the canvas scrolls the page.
            nodesDraggable={!narrow}
            panOnDrag={!narrow}
            zoomOnPinch={!narrow}
            zoomOnDoubleClick={!narrow}
            preventScrolling={!narrow}
            fitView
            fitViewOptions={{ padding: 0.12 }}
            minZoom={0.2}
            proOptions={{ hideAttribution: true }}
          >
            {!full && <Background />}
            {!full && !narrow && <Controls showInteractive={false} />}
          </ReactFlow>
        </div>
        {/* On a phone it stays in view while agents work and the page scrolls, left of the chat button. */}
        <div className={`border-t border-line bg-canvas py-4 pl-5 ${narrow ? 'pr-20' : 'pr-5'} ${narrow && (replaying || status?.run) ? 'sticky bottom-0 z-10' : ''}`}>
          <p className={`min-h-7 ${full && !narrow ? 'text-2xl font-medium' : 'text-base'}`} aria-live="polite">
            {line}
          </p>
          {replaying && replay.timeline && (
            <input
              type="range"
              aria-label="Position in the replay"
              className="mt-2 w-full accent-banana"
              min={0}
              max={replay.timeline.length}
              value={Math.min(replay.now, replay.timeline.length)}
              onChange={(e) => replay.seek(Number(e.target.value))}
            />
          )}
        </div>
      </div>
    </div>
  )
}
