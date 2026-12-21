import { type ReactNode, useState } from 'react'
import { Link } from 'react-router-dom'
import { agentLabel, useAgents, useAiModeSettings, useAiStatus, useStartAiRun } from '../api/aiMode'
import { type HostState, type OverviewProblems, type Problem, type ProblemLevel, useOverviewProblems } from '../api/overview'
import { useUpdateDiscoverySettings } from '../api/system'
import { Card } from '../components/Card'
import { ChevronDownIcon } from '../components/icons'
import { formatDuration, formatWhen } from '../lib/format'

const LEVEL: Record<ProblemLevel, { label: string; classes: string }> = {
  urgent: { label: 'Urgent', classes: 'bg-red-600 text-white' },
  soon: { label: 'Soon', classes: 'bg-orange-200 text-orange-950 dark:bg-orange-900 dark:text-orange-100' },
  later: { label: 'Later', classes: 'bg-fg-subtle/20 text-fg' },
}

const HOST_DOT: Record<HostState['state'], string> = {
  urgent: 'bg-red-600',
  soon: 'bg-orange-500',
  later: 'bg-fg-subtle',
  down: 'border-2 border-red-600',
  ok: 'bg-emerald-500',
  outside: 'border-2 border-emerald-500',
  not_assessed: 'border-2 border-dashed border-fg-subtle',
}

const HOSTS_SHOWN = 12
const EVIDENCE_SHOWN = 5

const quietButton =
  'inline-flex min-h-11 items-center justify-center rounded-control border border-line-strong px-4 text-sm font-medium text-fg hover:bg-fg-subtle/10'

const count = (n: number, noun: string) => `${n} ${noun}${n === 1 ? '' : 's'}`

function ago(iso: string): string {
  const minutes = Math.max(0, Math.round((Date.now() - Date.parse(iso)) / 60_000))
  if (minutes < 1) return 'just now'
  if (minutes < 60) return `${count(minutes, 'minute')} ago`
  const hours = Math.round(minutes / 60)
  return hours < 48 ? `${count(hours, 'hour')} ago` : `${count(Math.round(hours / 24), 'day')} ago`
}

/** Two hosts may share a name, so the address tells them apart. */
const hostId = (e: { host: string; ip: string | null }) => e.ip ?? e.host

/** Hosts where the same run read the same thing, so the evidence is shown once for all of them. */
function sameEvidence(evidence: Problem['evidence']): Problem['evidence'][] {
  const groups = new Map<string, Problem['evidence']>()
  for (const e of evidence) {
    const key = `${e.run_id} ${e.proof}`
    groups.set(key, [...(groups.get(key) ?? []), e])
  }
  return [...groups.values()]
}

function headline(data: OverviewProblems): string {
  const now = data.problems.filter((p) => p.level !== 'later').length
  if (now > 0) return now === 1 ? '1 thing needs your attention' : `${now} things need your attention`
  return data.last_checked ? 'Nothing needs your attention' : 'Nothing has been checked yet'
}

/** The banner: the answer in one sentence, and how much of the network it is based on. */
function Hero({ data }: { data: OverviewProblems }) {
  const { data: status } = useAiStatus()
  const start = useStartAiRun()
  const notAssessed = data.hosts.filter((h) => h.state === 'not_assessed').length
  const report = status?.last_run?.report_id
  const button = 'inline-flex min-h-9 items-center rounded-control px-3.5 text-sm font-medium disabled:opacity-60'
  return (
    <section className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 rounded-card bg-banana px-5 py-4 text-on-banana">
      <div className="min-w-0 flex-[1_1_420px]">
        <h1 className="text-xl font-semibold tracking-tight">{headline(data)}</h1>
        <p className="mt-0.5 text-sm">
          {data.last_checked
            ? `The agents last finished a check ${ago(data.last_checked)}.`
            : 'The AI agents have not finished a check, so this only shows what stopped answering.'}
          {notAssessed > 0 &&
            data.last_checked &&
            ` ${notAssessed} of ${count(data.hosts.length, 'host')} could not be assessed, so they may have problems nobody has seen.`}
        </p>
        {start.isError && <p className="mt-1 text-sm font-semibold">The check could not start: {start.error.message}</p>}
      </div>
      <div className="flex flex-wrap gap-2.5">
        {report && (
          <Link to={`/reports?report=${report}`} className={`${button} bg-on-banana text-white`}>
            Read the report
          </Link>
        )}
        {!data.last_checked && (
          <Link to="/ai/workflow?example=1" className={`${button} bg-on-banana text-white`}>
            Watch an example
          </Link>
        )}
        {status?.run ? (
          <Link to="/ai/workflow" className={`${button} border border-on-banana`}>
            Checking now, watch it
          </Link>
        ) : (
          status?.ai_enabled && (
            <button
              type="button"
              className={`${button} border border-on-banana`}
              disabled={start.isPending}
              onClick={() => start.mutate({ targets: [], dry_run: false })}
            >
              {data.last_checked ? 'Check again' : 'Check now'}
            </button>
          )
        )}
      </div>
    </section>
  )
}

function ProblemCard({ problem, open, onToggle }: { problem: Problem; open: boolean; onToggle: () => void }) {
  const [all, setAll] = useState(false)
  const hosts = new Map(problem.evidence.map((e) => [hostId(e), e.host]))
  const where = hosts.size === 1 ? [...hosts.values()][0] : count(hosts.size, 'host')
  const groups = sameEvidence(problem.evidence)
  const shown = all ? groups : groups.slice(0, EVIDENCE_SHOWN)
  const level = LEVEL[problem.level]
  return (
    <Card>
      <button
        type="button"
        aria-expanded={open}
        onClick={onToggle}
        className="flex w-full items-center gap-3 rounded-card px-5 py-3 text-left"
      >
        <span className={`w-14 shrink-0 rounded-md py-0.5 text-center text-xs font-semibold ${level.classes}`}>{level.label}</span>
        <span className="min-w-0 flex-1">
          <span className="block font-semibold leading-snug">{problem.title}</span>
          <span className="block text-sm text-fg-muted">
            {where}, found by {problem.found_by.join(' and ')}
          </span>
        </span>
        <ChevronDownIcon className={`h-5 w-5 shrink-0 text-fg-muted ${open ? 'rotate-180' : ''}`} />
      </button>
      {open && (
        <div className="flex flex-col gap-4 px-5 pb-5 text-sm">
          {problem.why && <p className="max-w-[64ch]">{problem.why}</p>}
          <div>
            <h3 className="mb-1.5 text-sm text-fg-muted">What was found</h3>
            <ul className="flex flex-col gap-3 rounded-control bg-canvas p-4 text-sm">
              {shown.map((group) => (
                <li key={`${group[0].run_id} ${group[0].proof}`}>
                  {group.map((e, i) => (
                    <span key={hostId(e)}>
                      {i > 0 && ', '}
                      {e.device_id === null ? (
                        <span className="font-medium">{e.host}</span>
                      ) : (
                        <Link to={`/devices/${e.device_id}`} className="font-medium hover:underline">
                          {e.host}
                        </Link>
                      )}
                      {e.ip && e.ip !== e.host && <span className="text-fg-muted"> {e.ip}</span>}
                    </span>
                  ))}
                  <span className="mt-0.5 block break-words font-mono text-xs text-fg-muted">{group[0].proof}</span>
                  {group[0].run_id !== null && (
                    <Link to={`/ai/runs/${group[0].run_id}`} className="text-fg underline underline-offset-2">
                      See every step of run #{group[0].run_id}
                    </Link>
                  )}
                </li>
              ))}
            </ul>
            {groups.length > EVIDENCE_SHOWN && (
              <button type="button" className="mt-2 text-sm font-medium hover:underline" onClick={() => setAll(!all)}>
                {all ? 'Show fewer' : `Show all ${groups.length}`}
              </button>
            )}
          </div>
          {problem.fix && (
            <div>
              <h3 className="mb-1 text-sm text-fg-muted">How to fix it</h3>
              <p className="max-w-[70ch] break-words">{problem.fix}</p>
            </div>
          )}
        </div>
      )}
    </Card>
  )
}

/** What decides how far to trust the results: whether they are current, who analysed them, and the god tool. */
function AiFacts() {
  const { data: settings } = useAiModeSettings()
  const { data: status } = useAiStatus()
  const { list: agents } = useAgents()
  if (!settings || !status) return null
  const { last_run: last, schedule } = status
  const active = (agents.data ?? []).filter((a) => a.enabled)
  const god = active.filter((a) => a.allow_changes && a.enabled_tools.includes('god_shell')).map(agentLabel)
  // An agent may have its own provider, or one to fall back to.
  const outside = [settings.llm_provider, ...active.flatMap((a) => [a.provider, a.fallback_provider])].includes('openrouter')
  // An agent may also override the model, so the one in settings is not always the one that runs.
  const models = Array.from(new Set(active.map((a) => a.model_override || settings.llm_model)))
  if (models.length === 0) models.push(settings.llm_model)
  const next = !settings.enabled
    ? null
    : status.run
      ? 'Checking now.'
      : schedule.schedule_enabled && schedule.next_run_at
        ? `Next check ${formatWhen(schedule.next_run_at)}.`
        : 'No check is scheduled.'
  return (
    <div className="flex flex-col gap-1.5 text-sm">
      {!settings.enabled && (
        <p className="font-medium">The AI agents are switched off, so no host is inspected again.</p>
      )}
      {settings.enabled && !status.run && last?.status === 'error' && (
        <p>
          <span className="font-medium text-red-600 dark:text-red-400">The last run failed.</span> What you see may be older.{' '}
          <Link to={`/ai/runs/${last.id}`} className="underline underline-offset-2">
            See what happened
          </Link>
        </p>
      )}
      {god.length > 0 && (
        <p>
          <span className="font-medium text-red-600 dark:text-red-400">God tool on:</span> {god.join(', ')} can run any command
          on a host.
        </p>
      )}
      <p className="break-words text-fg-muted">
        {models.length === 1 ? 'Model' : 'Models'}: {models.join(', ')},{' '}
        {outside ? 'with OpenRouter, so data leaves your network' : 'on your own model server'}.
        {next && ` ${next}`}
      </p>
    </div>
  )
}

function Agents({ data }: { data: OverviewProblems }) {
  return (
    <Card className="flex flex-col gap-4 p-5">
      <div>
        <h2 className="font-semibold leading-snug">What the agents did</h2>
        {data.last_run_seconds !== null && (
          <p className="text-sm text-fg-muted">Last check, {formatDuration(data.last_run_seconds * 1000)}</p>
        )}
      </div>
      {data.agents.length === 0 ? (
        <p className="text-sm text-fg-muted">They have not finished a check yet.</p>
      ) : (
        <ol>
          {data.agents.map((agent) => (
            <li key={agent.name} className="group flex gap-3.5">
              <span className="flex w-3.5 shrink-0 flex-col items-center" aria-hidden>
                <span className="mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full bg-banana" />
                <span className="w-0.5 flex-1 bg-line-strong group-last:hidden" />
              </span>
              <span className="min-w-0 pb-4">
                <span className="block text-sm font-semibold">{agent.label}</span>
                <span className="block text-sm text-fg-muted">{agent.did}</span>
              </span>
            </li>
          ))}
        </ol>
      )}
      <AiFacts />
      <Link to="/ai/workflow" className={`${quietButton} mt-auto`}>
        Open the agents' workflow
      </Link>
    </Card>
  )
}

function Hosts({ hosts }: { hosts: HostState[] }) {
  const [all, setAll] = useState(false)
  if (hosts.length === 0) return null
  return (
    <Card className="p-5">
      <h2 className="font-semibold leading-snug">Your {count(hosts.length, 'host')}</h2>
      <ul className="mt-4 grid grid-cols-2 gap-2.5 md:grid-cols-[repeat(auto-fill,minmax(176px,1fr))]">
        {(all ? hosts : hosts.slice(0, HOSTS_SHOWN)).map((host) => (
          <li key={host.device_id}>
            <Link
              to={`/devices/${host.device_id}`}
              title={host.ip && host.ip !== host.name ? `${host.name} (${host.ip})` : host.name}
              className="flex h-full min-h-21 flex-col justify-between gap-2 rounded-control bg-fg-subtle/10 px-3.5 py-3 hover:bg-fg-subtle/20"
            >
              <span className="flex min-w-0 items-center gap-2">
                <span className={`h-2.5 w-2.5 shrink-0 rounded-full ${HOST_DOT[host.state]}`} aria-hidden />
                <span className="min-w-0 break-all text-sm font-semibold md:truncate">{host.name}</span>
              </span>
              <span className="line-clamp-2 break-words text-sm leading-snug text-fg-muted">{host.label}</span>
            </Link>
          </li>
        ))}
      </ul>
      {hosts.length > HOSTS_SHOWN && (
        <button type="button" className={`${quietButton} mt-4`} onClick={() => setAll(!all)}>
          {all ? 'Show fewer' : `Show all ${hosts.length}`}
        </button>
      )}
    </Card>
  )
}

/** The new Overview: what needs you, why and how Banana knows. `children` are the setup offer and what waits
 * for an answer, which both Overviews show. */
export function OverviewBeta({ children }: { children?: ReactNode }) {
  const { data, isError } = useOverviewProblems()
  const update = useUpdateDiscoverySettings()
  // Undefined until the person opens or closes one, so the first problem starts open.
  const [picked, setPicked] = useState<string | null>()
  const open = picked === undefined ? data?.problems[0]?.key : picked

  return (
    <div className="flex flex-col gap-5">
      {isError && <p className="text-sm text-red-600">The problems could not be loaded. Is the backend up to date?</p>}
      {!data && !isError && <p className="text-fg-muted">Loading…</p>}
      {data && (
        <>
          <Hero data={data} />
          <div className="-mt-6 empty:hidden">{children}</div>
          <div className="grid items-start gap-5 xl:grid-cols-[2fr_1fr]">
            <section aria-label="Problems" className="flex min-w-0 flex-col gap-2.5">
              {data.problems.length === 0 && (
                <Card className="p-5">
                  <p className="text-fg-muted">
                    No problem is on record. Hosts marked "Not assessed" below were not looked at from the inside.
                  </p>
                </Card>
              )}
              {data.problems.map((problem) => (
                <ProblemCard
                  key={problem.key}
                  problem={problem}
                  open={problem.key === open}
                  onToggle={() => setPicked(problem.key === open ? null : problem.key)}
                />
              ))}
            </section>
            <Agents data={data} />
          </div>
          <Hosts hosts={data.hosts} />
        </>
      )}
      <p className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-fg-muted">
        <button
          type="button"
          className="font-medium text-fg hover:underline disabled:opacity-50"
          disabled={update.isPending}
          onClick={() => update.mutate({ overview_beta: false })}
        >
          Back to the classic Overview
        </button>
      </p>
    </div>
  )
}
