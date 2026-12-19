import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { agentLabel, type Agent, type AgentStateName, useAgents, useAiModeSettings, useAiStatus } from '../../api/aiMode'
import { Card } from '../../components/Card'
import { GodToolBadge } from '../../components/GodToolBadge'
import { PageHeader } from '../../components/PageHeader'
import { Segmented } from '../../components/Segmented'
import { AgentDetail } from './AgentDetail'
import { RunStatusPanel, SchedulePanel, StateBadge } from './AgentStatus'
import { buttonClasses, inputClasses } from './agentFields'

type StateFilter = 'all' | 'running' | 'stopped' | 'disabled'

const RUNNING: AgentStateName[] = ['working', 'waiting', 'paused']

function matchesFilter(filter: StateFilter, state: AgentStateName): boolean {
  if (filter === 'all') return true
  if (filter === 'running') return RUNNING.includes(state)
  return filter === 'disabled' ? state === 'disabled' : state === 'stopped' || state === 'scheduled'
}

function AgentRow({ agent, state, queued, selected }: { agent: Agent; state: AgentStateName; queued: number; selected: boolean }) {
  return (
    <Link
      to={`/ai/agents/${agent.name}`}
      aria-current={selected ? 'page' : undefined}
      className={`block rounded-control border px-3 py-2 transition-colors ${
        selected ? 'border-accent bg-accent-soft-strong' : 'border-transparent hover:bg-fg-subtle/10'
      }`}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="flex min-w-0 items-center gap-1.5 text-sm font-semibold" title={agent.name}>
          <span className="truncate">{agentLabel(agent)}</span>
          {agent.enabled_tools.includes('god_shell') && <GodToolBadge />}
          {!!agent.memory_count && (
            <span
              title={`${agent.memory_count} saved memory note(s)`}
              className="rounded-full bg-accent-soft-strong px-1.5 py-0.5 text-[10px] font-semibold text-accent-strong"
            >
              {agent.memory_count}
            </span>
          )}
        </span>
        <StateBadge state={state} queued={queued} />
      </div>
      <div className="mt-0.5 truncate text-xs text-fg-muted">{agent.role || 'No role description.'}</div>
      <div className="mt-0.5 text-xs text-fg-subtle">
        {agent.enabled_tools.length} tool(s){agent.allow_changes ? ', may change hosts' : ''}
      </div>
    </Link>
  )
}

export function AgentsPage() {
  const { name } = useParams<{ name: string }>()
  const agents = useAgents()
  const { data: status } = useAiStatus()
  const { data: aiSettings } = useAiModeSettings()
  const safeguardsRelaxed =
    !!aiSettings &&
    (aiSettings.cred_allow_unlisted_hosts ||
      aiSettings.cred_no_attempt_limit ||
      aiSettings.cred_trust_new_host_keys ||
      aiSettings.cred_pool_for_updates)
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState<StateFilter>('all')

  // Below lg the list and one agent are separate screens: an agent opens at its top, not where the list was.
  useEffect(() => {
    if (name && window.matchMedia?.('(max-width: 1023px)').matches) window.scrollTo(0, 0)
  }, [name])
  const listOnly = name ? 'max-lg:hidden' : ''

  const all = agents.list.data ?? []
  const info = (agent: Agent) => status?.agents.find((a) => a.name === agent.name)
  const stateOf = (agent: Agent): AgentStateName => info(agent)?.state ?? (agent.enabled ? 'stopped' : 'disabled')
  const selected = name ? all.find((a) => a.name === name) : all[0]

  const needle = query.trim().toLowerCase()
  const visible = all.filter(
    (a) =>
      matchesFilter(filter, stateOf(a)) &&
      (needle === '' ||
        [a.name, a.display_name ?? '', a.role, ...a.enabled_tools].some((text) => text.toLowerCase().includes(needle))),
  )

  return (
    <div>
      {name && (
        <Link to="/ai/agents" className="inline-block py-1 text-sm font-medium text-accent-strong hover:underline lg:hidden">
          ‹ All agents
        </Link>
      )}
      <div className={listOnly}>
      <PageHeader
        title="Agents"
        description="An agent is a model plus its harness: the instructions, tools, limits and safety settings around it. Each agent has its own. Agents never call each other: they subscribe to topics and publish to topics, and the message bus delivers. Pick an agent to see all of its settings; Edit opens it on its own screen."
        actions={
          <Link to="/ai/agents/new" className={buttonClasses}>
            Add agent
          </Link>
        }
      />
      {safeguardsRelaxed && (
        <p
          role="status"
          className="mt-4 rounded-control border border-red-300 bg-red-50 px-3 py-2 text-sm font-medium text-red-900 dark:border-red-900/50 dark:bg-red-950/30 dark:text-red-200"
        >
          Credential safeguards are relaxed.{' '}
          <Link to="/ai/config" className="underline">
            Review them in AI Settings
          </Link>
        </p>
      )}
      <RunStatusPanel />
      </div>
      <div className={`grid grid-cols-1 items-start gap-4 lg:mt-6 lg:grid-cols-[21rem_minmax(0,1fr)] ${name ? 'mt-3' : 'mt-6'}`}>
        <Card className={`p-3 lg:sticky lg:top-4 ${listOnly}`}>
          <input
            type="search"
            aria-label="Search agents"
            placeholder="Search name, role or tool"
            className={inputClasses}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <div className="mt-2">
            <Segmented<StateFilter>
              label="State filter"
              value={filter}
              onChange={setFilter}
              options={[
                { value: 'all', label: 'All' },
                { value: 'running', label: 'Running' },
                { value: 'stopped', label: 'Stopped' },
                { value: 'disabled', label: 'Disabled' },
              ]}
            />
          </div>
          <nav aria-label="Agents" className="mt-3 flex flex-col gap-1">
            {visible.map((agent) => (
              <AgentRow
                key={agent.id}
                agent={agent}
                state={stateOf(agent)}
                queued={info(agent)?.queued ?? 0}
                selected={agent.id === selected?.id}
              />
            ))}
            {visible.length === 0 && (
              <p className="px-1 py-2 text-sm text-fg-muted">
                {agents.list.isPending ? 'Loading…' : all.length === 0 ? 'No agents yet.' : 'No agent matches.'}
              </p>
            )}
          </nav>
        </Card>
        <div className={name ? 'min-w-0' : 'min-w-0 max-lg:hidden'}>
        {selected ? (
          <AgentDetail
            key={selected.id}
            agent={selected}
            all={all}
            state={info(selected)?.state}
            queued={info(selected)?.queued}
            runActive={status?.run != null}
            aiEnabled={status?.ai_enabled ?? false}
          />
        ) : (
          !agents.list.isPending && (
            <Card className="p-4 text-sm">
              {name ? (
                <>
                  There is no agent called <span className="font-mono">{name}</span>.{' '}
                  <Link to="/ai/agents" className="font-medium text-accent-strong hover:underline">
                    Back to the agents
                  </Link>
                </>
              ) : (
                'Add an agent to get started.'
              )}
            </Card>
          )
        )}
        </div>
      </div>
      <div className={listOnly}>
        <SchedulePanel />
      </div>
    </div>
  )
}
