import { Link } from 'react-router-dom'
import { type AgentActivity, type AgentStateName, type AiRunSummary, agentLabel, useAgents, useAiModeSettings, useAiStatus } from '../api/aiMode'
import { useDevices } from '../api/devices'
import { type Attention, type HealthBucket, type StatusCounts, useHealthTrend, useOverview } from '../api/overview'
import { useServices } from '../api/services'
import { useDiscoverySettings, useInternetAccess, useUpdateDiscoverySettings } from '../api/system'
import { AlertStateBadge } from '../components/AlertStateBadge'
import { Badge, type BadgeTone } from '../components/Badge'
import { Card } from '../components/Card'
import { GodToolBadge } from '../components/GodToolBadge'
import { HealthGauge, HealthRadar } from '../components/HealthGauge'
import {
  AlertsIcon,
  DevicesIcon,
  IntegrationsIcon,
  ServicesIcon,
} from '../components/icons'
import { PageHeader } from '../components/PageHeader'
import { StatusBadge } from '../components/StatusBadge'
import { SummaryTile } from '../components/SummaryTile'
import { formatDuration, formatPause } from '../lib/format'
import { useDoneSteps } from '../lib/setupSteps'
import { OverviewBeta } from './OverviewBeta'

type Overview = NonNullable<ReturnType<typeof useOverview>['data']>

/** Percentage of checked things that are healthy; a degraded one counts for half. Unknown ones are not counted. */
function healthPercent(counts: StatusCounts): number | null {
  const checked = counts.up + counts.down + counts.degraded
  return checked === 0 ? null : Math.round(((counts.up + counts.degraded / 2) / checked) * 100)
}

function healthScore(data: Overview): number {
  const parts = [healthPercent(data.devices), healthPercent(data.services)].filter((p): p is number => p !== null)
  return parts.length === 0 ? 100 : Math.round(parts.reduce((a, b) => a + b, 0) / parts.length)
}

function Panel({
  title,
  to,
  children,
  className = '',
}: {
  title: string
  to?: string
  children: React.ReactNode
  className?: string
}) {
  return (
    <Card className={`p-4 ${className}`}>
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-base font-medium text-fg">{title}</h2>
        {to && (
          <Link to={to} className="text-xs text-fg-muted hover:text-accent-strong">
            More ›
          </Link>
        )}
      </div>
      {children}
    </Card>
  )
}

function Strip({ label, buckets, pick }: { label: string; buckets: HealthBucket[]; pick: (b: HealthBucket) => number | null }) {
  return (
    <div className="flex items-center gap-3">
      <span className="w-16 shrink-0 text-xs text-fg-muted">{label}</span>
      <div className="flex flex-1 gap-0.5">
        {buckets.map((bucket) => {
          const value = pick(bucket)
          const color =
            value === null ? 'bg-fg-subtle/25' : value >= 0.99 ? 'bg-emerald-500' : value >= 0.9 ? 'bg-amber-500' : 'bg-red-500'
          const title = `${new Date(bucket.hour).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}: ${
            value === null ? 'no data' : `${Math.round(value * 100)}% ok`
          }`
          return <span key={bucket.hour} title={title} className={`h-4 flex-1 rounded-[2px] ${color}`} />
        })}
      </div>
    </div>
  )
}

/** Keeps the wizard within reach once it was finished or dismissed. */
function SetupAgain() {
  const done = Object.values(useDoneSteps())
  return (
    <Card className="mt-6 flex flex-wrap items-center justify-between gap-3 px-5 py-3 text-sm">
      <span>
        <span className="font-medium">Setup wizard</span>{' '}
        <span className="text-fg-muted">
          {done.filter(Boolean).length} of {done.length} steps done
        </span>
      </span>
      <Link
        to="/setup"
        className="rounded-control border border-line bg-surface px-3 py-1.5 font-medium text-fg hover:bg-fg-subtle/10"
      >
        Run again
      </Link>
    </Card>
  )
}

/** Offers the setup wizard: prominently until it is finished or dismissed, as a slim row afterwards. */
function SetupOffer() {
  const { data: settings } = useDiscoverySettings()
  const update = useUpdateDiscoverySettings()
  if (!settings) return null
  if (settings.setup_dismissed) return <SetupAgain />
  return (
    <Card className="mt-6 flex flex-wrap items-center justify-between gap-4 p-5">
      <div>
        <h2 className="text-base font-semibold">Set up Banana</h2>
        <p className="mt-1 text-sm text-fg-muted">
          Find your devices, choose what to monitor, turn on alerts and start the AI agents. Every step is optional, and you
          can run it again from here.
        </p>
      </div>
      <div className="flex items-center gap-3">
        <button
          type="button"
          className="text-sm text-fg-muted hover:underline disabled:opacity-50"
          disabled={update.isPending}
          onClick={() => update.mutate({ setup_dismissed: true })}
        >
          Dismiss
        </button>
        <Link
          to="/setup"
          className="rounded-control bg-accent px-3 py-1.5 text-sm font-medium text-on-accent transition-colors hover:brightness-95"
        >
          Start setup
        </Link>
      </div>
    </Card>
  )
}

const AGENT_ACTIVITY: Record<Exclude<AgentActivity, null>, string> = {
  llm: 'Waiting for the model',
  tool: 'Running a tool',
  held: 'Waiting for your approval',
}

const AGENT_STATE: Record<AgentStateName, string> = {
  working: 'Working',
  waiting: 'Idle',
  paused: 'Paused',
  scheduled: 'Ready',
  stopped: 'Stopped',
  disabled: 'Off',
}

/** "250k" for token counts, so the line stays short. */
function thousands(n: number): string {
  return n >= 1000 ? `${Math.round(n / 1000)}k` : String(n)
}

/** One line on what the last finished run did, linking to its report, or to its trace when it failed. */
function LastRunLine({ run }: { run: AiRunSummary }) {
  const minutes = run.finished_at ? ` in ${formatDuration(Date.parse(run.finished_at) - Date.parse(run.started_at))}` : ''
  const saved = run.dry_run ? 'dry run, nothing saved' : `${run.services_recorded} ${run.services_recorded === 1 ? 'service' : 'services'} saved`
  const [to, label] =
    run.status !== 'error' && run.report_id ? [`/reports?report=${run.report_id}`, 'Report'] : [`/ai/runs/${run.id}`, 'Trace']
  return (
    <p className="mt-3 text-sm">
      <span className="text-fg-muted">Last run: </span>
      {run.targets.length} {run.targets.length === 1 ? 'host' : 'hosts'}, {saved}{minutes},{' '}
      <span title="Tokens the model read and wrote. Each call re-reads the whole conversation, so far more go in than come out.">
        {thousands(run.prompt_tokens)} tokens in / {thousands(run.completion_tokens)} out
      </span>
      .{' '}
      <Link to={to} className="whitespace-nowrap text-accent-strong hover:underline">
        {label} ›
      </Link>
    </p>
  )
}

/** What waits for a human, each with the one button that deals with it. Hidden when nothing does. */
/** The agents' settings and how their runs are going, from the same status the AI Workflow page polls. */
function AiTile() {
  const { data: settings } = useAiModeSettings()
  const { data: status } = useAiStatus()
  const { list: agents } = useAgents()
  const { data: internet } = useInternetAccess()
  const { data: discovery } = useDiscoverySettings()
  if (!settings || !status) return null

  const { run, last_run: last, schedule } = status
  const godAgents = new Set((agents.data ?? []).filter((a) => a.enabled_tools.includes('god_shell')).map((a) => a.name))
  const askFirst = (agents.data ?? []).filter((a) => a.enabled && a.require_approval !== 'none').map(agentLabel)
  const working = status.agents.filter((a) => a.state === 'working').length
  const [tone, label, detail]: [BadgeTone, string, string] = !settings.enabled
    ? ['neutral', 'Off', 'The AI agents are switched off. Monitoring and alerts work without them.']
    : run
      ? run.paused
        ? ['warn', 'Paused', 'A run is paused and waits for you on the AI Workflow page.']
        : ['info', 'Running', `A run is in progress, ${working} ${working === 1 ? 'agent' : 'agents'} working now.`]
      : last?.status === 'error'
        ? ['bad', 'Last run failed', last.error ?? 'The last run ended with an error.']
        : last
          ? ['ok', 'Healthy', `The last run finished ${new Date(last.finished_at ?? last.started_at).toLocaleString()}.`]
          : ['neutral', 'No run yet', 'The agents have not run yet.']

  return (
    <Card className="p-4">
      <h2 className="mb-3 flex items-center justify-between text-base font-medium">
        AI agents
        <Badge tone={tone}>{label}</Badge>
      </h2>
      <p className="text-sm text-fg-muted">{detail}</p>
      {settings.enabled && (
        <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
          <dt className="text-fg-muted">Model</dt>
          <dd className="truncate">
            {settings.llm_model} <span className="text-fg-subtle">({settings.llm_provider === 'openrouter' ? 'OpenRouter' : 'local'})</span>
          </dd>
          <dt className="text-fg-muted">Loop trigger</dt>
          <dd>{schedule.schedule_enabled ? `On, ${formatPause(schedule.schedule_interval_seconds)} between runs` : 'Off'}</dd>
          {schedule.schedule_enabled && schedule.next_run_at && !run && (
            <>
              <dt className="text-fg-muted">Next run</dt>
              <dd>{new Date(schedule.next_run_at).toLocaleString()}</dd>
            </>
          )}
          <dt className="text-fg-muted">Approval</dt>
          <dd>
            <Link to="/ai/agents" className="hover:text-accent-strong">
              {askFirst.length > 0 ? `${askFirst.join(', ')} ${askFirst.length === 1 ? 'asks' : 'ask'} you first` : 'Only to install updates'}
            </Link>
          </dd>
          {discovery && (
            <>
              <dt className="text-fg-muted">nmap</dt>
              <dd title="In a test of 25 hosts nmap named 75 services instead of 61, with exact versions; the scan took about 3.5 minutes instead of 1.">
                {discovery.nmap_installed ? (
                  'Installed: services get exact names and versions'
                ) : (
                  <>
                    Not installed: <span className="font-mono text-xs">sudo apt install nmap</span> names more services and
                    their versions (scans take longer)
                  </>
                )}
              </dd>
            </>
          )}
          <dt className="text-fg-muted">Limits</dt>
          <dd>
            <Link to="/ai/config#internet" className="hover:text-accent-strong">
              {schedule.max_run_minutes} min per run, internet{' '}
              {!internet || internet.agents.length === 0 ? 'not used' : internet.blocked ? 'blocked' : 'allowed'}
            </Link>
          </dd>
        </dl>
      )}
      {settings.enabled && status.agents.length > 0 && (
        <ul className="mt-3 divide-y divide-line border-y border-line text-sm">
          {status.agents.map((a) => (
            <li key={a.name} className="flex items-center justify-between gap-3 py-1">
              <span className="flex min-w-0 items-center gap-1.5">
                <span className="truncate">{agentLabel(a)}</span>
                {godAgents.has(a.name) && <GodToolBadge />}
              </span>
              <span className={`shrink-0 text-xs ${a.state === 'working' ? 'font-medium text-emerald-600' : 'text-fg-muted'}`}>
                {a.state === 'working' && a.activity ? AGENT_ACTIVITY[a.activity] : AGENT_STATE[a.state]}
              </span>
            </li>
          ))}
        </ul>
      )}
      {settings.enabled && last && last.status !== 'running' && <LastRunLine run={last} />}
      <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs">
        <Link to="/ai/workflow" className="text-fg-muted hover:text-accent-strong">
          Workflow ›
        </Link>
        <Link to="/reports" className="text-fg-muted hover:text-accent-strong">
          Reports ›
        </Link>
        <Link to="/ai/config" className="text-fg-muted hover:text-accent-strong">
          Settings ›
        </Link>
      </div>
    </Card>
  )
}

function AttentionList({ attention }: { attention: Attention }) {
  const { services_to_review: toReview, approvals, failed_run_id: failedRun, alerts_missing: alertsMissing } = attention
  const items = [
    approvals > 0 && {
      text: `${approvals} agent ${approvals === 1 ? 'request waits' : 'requests wait'} for your approval`,
      action: 'Answer',
      to: '/ai/messages',
    },
    failedRun !== null && { text: `The last AI run (#${failedRun}) ended with an error`, action: 'See what happened', to: `/ai/runs/${failedRun}` },
    alertsMissing && { text: 'No alert is switched on, so you are not told when something breaks', action: 'Add an alert', to: '/alerts' },
    toReview > 0 && {
      text: `${toReview} ${toReview === 1 ? 'service' : 'services'} found and not monitored yet`,
      action: 'Review',
      to: '/discovery',
    },
  ].filter((item) => item !== false)
  if (items.length === 0) return null
  return (
    <Card className="mt-6 px-5 py-4">
      <h2 className="text-base font-semibold">Needs your attention</h2>
      <ul className="mt-2 divide-y divide-line text-sm">
        {items.map((item) => (
          <li key={item.to} className="flex flex-wrap items-center justify-between gap-3 py-2">
            <span>{item.text}</span>
            <Link to={item.to} className="rounded-control border border-line bg-surface px-3 py-1.5 font-medium text-fg hover:bg-fg-subtle/10">
              {item.action}
            </Link>
          </li>
        ))}
      </ul>
    </Card>
  )
}

export function OverviewPage() {
  const { data, isLoading } = useOverview()
  const { data: settings, isPending } = useDiscoverySettings()
  const update = useUpdateDiscoverySettings()
  if (isPending) return <p className="text-fg-muted">Loading…</p>
  if (settings?.overview_beta) {
    return (
      <OverviewBeta>
        {!settings.setup_dismissed && <SetupOffer />}
        {data?.attention && <AttentionList attention={data.attention} />}
      </OverviewBeta>
    )
  }
  return (
    <div>
      <PageHeader
        title="Overview"
        description="What's broken right now, and why."
        actions={
          <button
            type="button"
            className="rounded-control border border-line bg-surface px-3 py-1.5 text-sm font-medium text-fg hover:bg-fg-subtle/10 disabled:opacity-50"
            disabled={update.isPending}
            onClick={() => update.mutate({ overview_beta: true })}
          >
            Try the new Overview (beta)
          </button>
        }
      />
      <SetupOffer />
      {data?.attention && <AttentionList attention={data.attention} />}
      {isLoading || !data ? <p className="mt-6 text-fg-muted">Loading…</p> : <Dashboard data={data} />}
    </div>
  )
}

function Dashboard({ data }: { data: Overview }) {
  const { data: trend } = useHealthTrend()
  const { data: devices } = useDevices()
  const { data: services } = useServices({ sort: 'latency', order: 'desc' })

  const firing = data.firing_alerts
  const integrationTotal = data.integrations_ok + data.integrations_error
  const axes = [
    { label: 'Devices', value: healthPercent(data.devices) ?? 100 },
    { label: 'Services', value: healthPercent(data.services) ?? 100 },
    { label: 'Integrations', value: integrationTotal === 0 ? 100 : Math.round((data.integrations_ok / integrationTotal) * 100) },
  ]
  const broken = [
    ...(devices ?? []).filter((d) => d.status === 'down' || d.status === 'degraded').map((d) => ({
      key: `d${d.id}`,
      to: `/devices/${d.id}`,
      name: d.display_name,
      kind: 'Device',
      status: d.status,
    })),
    ...(services ?? []).filter((s) => s.status === 'down').map((s) => ({
      key: `s${s.id}`,
      to: '/services',
      name: s.name,
      kind: 'Service',
      status: s.status,
    })),
  ].slice(0, 5)
  const slowest = (services ?? []).filter((s) => s.status === 'up' && s.last_latency_ms != null).slice(0, 5)

  return (
    <div className="mt-6 grid grid-cols-1 gap-4 lg:grid-cols-4">
      <Card className="flex flex-col items-center gap-2 p-4 lg:col-span-2">
        <HealthGauge score={healthScore(data)} />
        <p className="px-2 text-center text-xs text-fg-muted">
          Average of device health and service health. Each is the share of checked items that are up, with a degraded one
          counting as half and unknown ones left out. Green is 75 or more, amber 50 to 74, red below 50. Integrations appear on
          the radar but do not affect the score.
        </p>
        <HealthRadar axes={axes} />
        <div className="mt-2 w-full border-t border-line pt-3">
          <div className="flex items-center justify-between">
            <span className="text-base font-medium">Pending alerts</span>
            <Link to="/alerts" className="font-mono text-xl tabular-nums text-fg hover:text-accent-strong">
              {firing.length}
            </Link>
          </div>
          {firing.length === 0 ? (
            <p className="py-6 text-center text-sm text-fg-muted">No pending alerts.</p>
          ) : (
            <ul className="mt-2 divide-y divide-line text-sm">
              {firing.slice(0, 5).map((state) => (
                <li key={state.id} className="flex items-center justify-between py-2">
                  <span>
                    {(state.entity_type === 'device'
                      ? devices?.find((d) => d.id === state.entity_id)?.display_name
                      : state.entity_type === 'service' && services?.find((s) => s.id === state.entity_id)?.name) ||
                      `${state.entity_type} #${state.entity_id}`}
                  </span>
                  <AlertStateBadge state={state.state} />
                </li>
              ))}
            </ul>
          )}
        </div>
      </Card>

      <div className="flex flex-col gap-4 self-start lg:col-span-2">
        <Card className="p-4">
          <h2 className="mb-3 text-base font-medium">Network overview</h2>
          <div className="grid grid-cols-2 gap-4">
            <SummaryTile icon={<DevicesIcon className="h-5 w-5" />} label="Devices" value={data.devices.up + data.devices.down + data.devices.degraded + data.devices.unknown} />
            <SummaryTile icon={<ServicesIcon className="h-5 w-5" />} label="Services" value={data.services.up + data.services.down + data.services.degraded + data.services.unknown} />
            <SummaryTile icon={<IntegrationsIcon className="h-5 w-5" />} label="Integrations" value={integrationTotal} tone={data.integrations_error > 0 ? 'bad' : 'neutral'} />
            <SummaryTile icon={<AlertsIcon className="h-5 w-5" />} label="Firing" value={firing.length} tone={firing.length > 0 ? 'bad' : 'ok'} />
          </div>
        </Card>
        <AiTile />
      </div>

      <Panel title="24h health trend" className="lg:col-span-4">
        <div className="flex flex-col gap-2">
          <Strip label="Devices" buckets={trend?.buckets ?? []} pick={(b) => b.devices} />
          <Strip label="Services" buckets={trend?.buckets ?? []} pick={(b) => b.services} />
        </div>
        <p className="mt-2 text-xs text-fg-subtle">Share of checks that succeeded in each hour; grey means nothing was checked.</p>
      </Panel>

      <Card className="p-4 lg:col-span-2">
        <h2 className="mb-3 flex items-center justify-between text-base font-medium">
          Down or degraded
          <Link to="/devices" className="text-xs font-normal text-fg-muted hover:text-accent-strong">
            More ›
          </Link>
        </h2>
        {broken.length === 0 ? (
          <p className="py-4 text-sm text-fg-muted">Nothing is down or degraded.</p>
        ) : (
          <ul className="divide-y divide-line text-sm">
            {broken.map((item) => (
              <li key={item.key} className="flex items-center justify-between gap-2 py-2">
                <Link to={item.to} className="min-w-0 truncate hover:underline">
                  {item.name}
                  <span className="ml-1 text-xs text-fg-subtle">{item.kind}</span>
                </Link>
                <StatusBadge status={item.status} />
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card className="p-4 lg:col-span-2">
        <h2 className="mb-3 flex items-center justify-between text-base font-medium">
          Slowest services
          <Link to="/services" className="text-xs font-normal text-fg-muted hover:text-accent-strong">
            More ›
          </Link>
        </h2>
        {slowest.length === 0 ? (
          <p className="py-4 text-sm text-fg-muted">No latency data yet.</p>
        ) : (
          <ul className="divide-y divide-line text-sm">
            {slowest.map((service) => (
              <li key={service.id} className="flex items-center justify-between gap-2 py-2">
                <span className="min-w-0 truncate">{service.name}</span>
                <span className="font-mono text-xs tabular-nums text-fg-muted">{service.last_latency_ms?.toFixed(0)} ms</span>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Panel title="Recent events" to="/events" className="lg:col-span-4">
        {data.recent_events.length === 0 ? (
          <p className="text-sm text-fg-muted">No events yet.</p>
        ) : (
          <ul className="divide-y divide-line text-sm">
            {data.recent_events.map((event) => (
              <li key={event.id} className="py-2">
                <span className="font-mono text-xs text-fg-muted">{new Date(event.ts).toLocaleTimeString()}</span> {event.message}
              </li>
            ))}
          </ul>
        )}
      </Panel>
    </div>
  )
}
