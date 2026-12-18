import { useState } from 'react'
import { Link } from 'react-router-dom'
import { agentLabel, useAgents, useAiRun, useAiRuns, useMessages, useToolUsage } from '../../api/aiMode'
import { Card } from '../../components/Card'
import { PageHeader } from '../../components/PageHeader'
import { explainMessage, messageText, topicMatches } from '../../lib/bus'
import { explainStep } from './Trace'

const LOOP = [
  { title: '1. Observe', body: 'The model receives the instructions (system prompt), the message it was given, and everything that has happened so far in this turn.' },
  { title: '2. Decide', body: 'It picks the next move: call a tool such as nmap, or stop and write an answer. It is guessing the most useful next step, like an engineer would.' },
  { title: '3. Act', body: 'The harness checks the request against the guardrails, runs the real command, and captures the output.' },
  { title: '4. Learn', body: 'The output goes back to the model as a new message. It reads it, and the loop repeats until it is done or hits its loop limit.' },
]

/** The stock team, as seeded on a new installation. Each card is one agent with its own prompt and tools. */
const TEAM = [
  { title: 'Master Discoverer', name: 'discoverer', body: 'Looks at each host from the outside. One scan_host call finds the open ports on every target, names the service behind each, and saves it. It hands anything suspicious to the Security Investigator.', changes: 'Never changes a host.' },
  { title: 'Health Inspector (Bellaco)', name: 'bellaco', body: 'Logs in to each host and checks its health: operating system and patch level, pending updates, full disks, failed services, pending reboots. It recommends a fix for each problem.', changes: 'May install updates, and only after you approve each call.' },
  { title: 'Security Investigator (Sinverguenza)', name: 'sinverguenza', body: 'Logs in to each host and looks for signs of an attack: unknown logins, odd processes, changed accounts or SSH keys, cleared logs, unknown files. It hashes suspicious files and checks them with VirusTotal when a key is saved.', changes: 'Read-only: never changes a host.' },
  { title: 'Reporter', name: 'reporter', body: 'Waits until the run ends, then writes one report per network from what the others found, with a short analysis.', changes: 'Never changes a host.' },
]

/** What the harness adds to the model, and where to see each part in the app. */
const HARNESS = [
  { title: 'Instructions and context', body: 'The system prompt and the messages the model reads before it answers.', to: '/ai/agents', where: 'Agents' },
  { title: 'Tools', body: 'The only way the model can affect anything. Each agent gets only the tools you switch on for it.', to: '/ai/tools', where: 'Agent harness' },
  { title: 'Checks and approval', body: 'Every tool request is checked before it runs. Installing updates always waits for a person.', to: '/ai/messages', where: 'Messages' },
  { title: 'Limits', body: 'How long a run may take, how many model calls an agent may make, and a switch that blocks the internet.', to: '/ai/config', where: 'AI settings' },
  { title: 'Memory', body: 'A model forgets everything between calls. The harness stores notes and hands them back when they are useful.', to: '/ai/knowledge', where: 'Knowledge' },
  { title: 'Record', body: 'Every model reply and tool call is saved, so you can check how the agent reached its answer.', to: '/ai/runs', where: 'Run history' },
]

/** In the order a call really meets them: see orchestrator._run_tool and tool_pipeline.trace_call. */
const TOOL_GATES = [
  { title: 'Does this agent hold the tool?', body: 'The model is only offered the tools enabled for that agent. Asking for any other name is refused, however it is worded.' },
  { title: 'May the agent change hosts?', body: 'apply_updates, which installs updates, and god_shell, the god tool that runs any command, need "May change hosts" on the agent, whatever the model asks. Web requests (submit_http_form) are not covered by this step, although some can change a device.' },
  { title: 'Does a human approve it?', body: 'Installing updates always waits for a person. Other tools, web requests included, wait only if the agent is set to ask before tool calls. The run pauses until you answer.' },
  { title: 'Do your guardrails allow the arguments?', body: 'Your regular-expression rules look at every argument value, including list items such as nmap flags. A rule covers custom and host-inspection tools by default, or every tool if you set it to. The god tool (god_shell) skips them: you turned it on to run anything.' },
  { title: 'Is the internet allowed?', body: 'Web tools stop at the administrator\'s kill switch, which no agent can change.' },
  { title: 'Do the tool\'s own checks pass?', body: 'This is where most refusals happen: the target must be inside a configured network, nmap flags must be on an allowlist, an SSH command must be read-only, a URL must be public. Each tool has its own.' },
  { title: 'Run, then trim', body: 'Only now does anything run, as a program on the Banana host, inside the Banana process, over the network, or on the target machine. The output is cut to a fixed size and handed back to the model as a new message.' },
]

const TIMING_CONCEPTS = [
  { title: 'Independent loops', body: 'Every enabled agent runs as its own task on the same event loop, started the moment a run begins. They are concurrent, not sequential: one agent running a tool or waiting on the model never blocks another agent from doing the same at the same time.' },
  { title: 'Reacting, not calling', body: 'An agent only wakes up when a message matching its subscription lands in its own queue. Publishing never waits for a reply, so a fast agent can publish several messages before a slower one has even read its first.' },
  { title: 'Model-call gate', body: 'Every agent on one Ollama host shares the same GPU, so model calls take turns: one at a time across the whole run by default. The agents still work side by side; only the model is shared. OpenRouter is a hosted API that tolerates more, so its default is 4. Both are configurable under Settings > AI ("Max concurrent Ollama/OpenRouter calls"), independently of each other.' },
  { title: 'Tool-call gate', body: 'Separately, up to 4 tool calls run at once across the whole run - whether that is one agent’s turn asking for several tools, or several agents each mid-tool-call at the same moment.' },
  { title: 'Time limits, three levels', body: 'A run has an overall deadline ("Time limit per run"). Each agent has its own "Loop limit": how many model calls it may make answering one message before it is forced to stop and answer anyway. Each individual model call has its own "Model call timeout".' },
  { title: 'Live activity, not just busy/idle', body: 'The Workflow and Map pages show each agent’s actual activity - Waiting on model reply, Running tool call(s), or Held for approval - instead of a single working/waiting flag, so a stuck Ollama call looks different from a long-running nmap scan.' },
]

const BUS_CONCEPTS = [
  { title: 'Agent', body: 'One model with its own prompt, tools, settings and loop limit. An agent has no idea how many other agents exist; it only reads messages and publishes messages.' },
  { title: 'Topic', body: 'A name for a kind of message, written as dot-separated words: task.discoverer, discovery.service.found, result.discoverer. A topic is not a mailbox and has no owner.' },
  { title: 'Publish', body: 'An agent hands the bus a message and a topic. It never says who should receive it. That is what decouples agents: you can add a listener without touching the sender.' },
  { title: 'Subscribe', body: 'An agent declares topic patterns it wants. The bus delivers a copy of every matching message to it. The pattern * matches one word; # matches the rest (result.# matches result.discoverer and result.a.b).' },
  { title: 'Envelope', body: 'Every message carries: an id, topic, publisher, the payload, a conversation (correlation) id shared by every message that grew out of one task, a hop count, and an optional reply_to topic.' },
  { title: 'Log first, then deliver', body: 'The bus writes each message to the database before handing it to anyone, so the Messages page can show exactly what happened even after a restart. Each recipient has a delivery state: delivered, then acked once it finished handling it.' },
  { title: 'Human in the loop', body: 'An agent can be set so its messages or tool calls wait for you. The message is stored as held and nobody receives it until you approve it, edit it, or reject it with a reason that the agent sees.' },
  { title: 'Loop protection', body: 'Agents that answer each other could talk forever. Each message counts a hop from the original task, and a run has a maximum number of hops, messages and minutes. You can also pause or stop a run.' },
]

const GLOSSARY: [string, string][] = [
  ['Model', 'The language model (served by Ollama) that reads text and produces the next action.'],
  ['System prompt', 'Standing instructions placed at the start of every turn. Edit them per agent under Agents.'],
  ['Tool calling', 'The model answers with a structured request such as run_nmap(target=...) instead of prose. It never executes anything itself.'],
  ['Tokens', 'Chunks of text the model reads (in) and writes (out). Each step re-reads the whole conversation, so input tokens grow as a turn goes on.'],
  ['Temperature', 'How adventurous the model is. Low values repeat the most likely choice; higher values explore.'],
  ['Guardrails', 'Rules enforced by the application, outside the model: target limits, flag allowlist, timeouts. The model cannot talk its way past them, and they apply to every agent.'],
  ['Dry run', 'The agents explore for real, but scan_host saves nothing and record_service calls are only simulated, so nothing is written.'],
  ['Pub/sub', 'Publish/subscribe: senders and receivers know only topics, never each other. The same model MQTT, NATS and Kafka use, here running inside this process.'],
  ['Broker / bus', 'The component that matches published messages to subscriptions. Here it is a small in-process module (backend/app/llm/bus.py); there is no external server.'],
  ['Correlation id', 'An id copied from message to message so everything that came from one task can be grouped into one conversation.'],
  ['Ack', 'Acknowledgement: the recipient tells the bus it finished handling a message. A run is finished when every message is acked and none is waiting for you.'],
  ['Held message', 'A message waiting for a human decision. It is logged but not delivered.'],
  ['Event loop', 'The single thread that runs every agent’s coroutine, switching between them while each one waits on I/O (a model call, SSH, HTTP). This is how many agents run "at once" in one process without separate threads.'],
  ['Concurrency gate', 'A counter that only lets a limited number of a certain kind of call run at once; everything past the limit simply waits its turn. Used here for model calls (per provider) and for tool calls.'],
  ['Activity', 'An agent’s moment-to-moment status while a run is active: waiting on a model reply, running a tool call, or held for your approval - shown live on the Workflow and Map pages.'],
]

function MatchTester() {
  const [pattern, setPattern] = useState('result.#')
  const [topic, setTopic] = useState('result.discoverer')
  const matches = topicMatches(pattern, topic)
  const input = 'rounded-control border border-line bg-surface px-2 py-1 font-mono text-sm'
  return (
    <Card className="p-4">
      <div className="text-sm font-medium">Try the matcher</div>
      <p className="mt-1 text-xs text-fg-muted">This is the exact function the bus uses to decide who receives a message.</p>
      <div className="mt-3 flex flex-wrap items-center gap-3 text-sm">
        <label className="flex items-center gap-2">
          Subscription pattern
          <input className={input} value={pattern} onChange={(e) => setPattern(e.target.value)} />
        </label>
        <label className="flex items-center gap-2">
          Published topic
          <input className={input} value={topic} onChange={(e) => setTopic(e.target.value)} />
        </label>
        <span className={matches ? 'font-medium text-emerald-600' : 'font-medium text-red-600'}>
          {matches ? 'delivered' : 'not delivered'}
        </span>
      </div>
    </Card>
  )
}

export function AiLearnPage() {
  const { data: runs } = useAiRuns()
  const finished = runs?.find((r) => r.status !== 'running')
  const { data: run } = useAiRun(finished?.id)
  const { data: messages } = useMessages(finished?.id)
  const { list: agents } = useAgents()
  const stopped = useToolUsage().data
    ?.filter((u) => u.stopped_run_id != null)
    .sort((a, b) => (b.stopped_run_id ?? 0) - (a.stopped_run_id ?? 0))[0]

  return (
    <div>
      <PageHeader
        title="How the agents work"
        description="An AI agent is a language model in a loop with tools. A team of agents is several of those loops, running concurrently, that coordinate only by publishing and subscribing to messages. This page explains both, how their timing and concurrency limits work, and replays a real run from your network."
      />

      <h2 className="mt-6 text-lg font-semibold">Part 1: one agent</h2>
      <div className="mt-3 grid gap-4 md:grid-cols-4">
        {LOOP.map((s) => (
          <Card key={s.title} className="p-4">
            <div className="text-sm font-semibold text-fg">{s.title}</div>
            <p className="mt-2 text-sm text-fg-muted">{s.body}</p>
          </Card>
        ))}
      </div>

      <h3 className="mt-6 text-base font-semibold">The model and its harness</h3>
      <p className="mt-2 max-w-3xl text-sm text-fg-muted">
        The model only reads text and writes text. Everything around it that turns it into an agent is called the{' '}
        <strong className="font-semibold text-fg">harness</strong>: it runs the loop above, offers the tools, checks each
        request, and stops the agent when a limit is reached. Here, Banana is the harness. You can swap the model and keep
        the same harness, and the same model can do well or badly depending on the harness around it.
      </p>
      <div className="mt-3 grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        {HARNESS.map((s) => (
          <Card key={s.title} className="p-4">
            <div className="text-sm font-semibold text-fg">{s.title}</div>
            <p className="mt-2 text-sm text-fg-muted">
              {s.body}{' '}
              <Link className="whitespace-nowrap text-accent-strong hover:underline" to={s.to}>
                See {s.where}
              </Link>
            </p>
          </Card>
        ))}
      </div>

      <h2 className="mt-8 text-lg font-semibold">Part 2: a team that talks through a message bus</h2>
      <p className="mt-2 max-w-3xl text-sm text-fg-muted">
        With several agents the question is how they cooperate. The simplest answer, one agent calling another
        directly, makes every agent depend on every other. Publish/subscribe removes that: a publisher only names a
        topic, and the bus delivers to whoever subscribed. Banana starts with four agents:
      </p>
      <div className="mt-3 grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        {TEAM.map((a) => (
          <Card key={a.name} className="p-4">
            <div className="text-sm font-semibold text-fg">{a.title}</div>
            <div className="font-mono text-xs text-fg-muted">{a.name}</div>
            <p className="mt-2 text-sm text-fg-muted">{a.body}</p>
            <p className="mt-2 text-xs text-fg-muted">{a.changes}</p>
          </Card>
        ))}
      </div>
      <p className="mt-3 max-w-3xl text-sm text-fg-muted">
        The two inspectors look inside hosts, so they need a login: an{' '}
        <Link className="text-accent-strong hover:underline" to="/integrations">integration</Link> or a stored credential
        for the host. Without one they can only report that they could not check it. In a run the flow is:
      </p>
      <ol className="mt-3 max-w-3xl list-decimal pl-5 text-sm text-fg-muted">
        <li>You start a run. If you did not give explicit targets, they come from devices on a configured network, skipping any marked <Link className="text-accent-strong hover:underline" to="/devices">Inactive</Link> (down for more than a few days). The app publishes a <span className="font-mono">task.discoverer</span> message with the targets.</li>
        <li>The <span className="font-mono">discoverer</span> is subscribed to that topic, so it receives the message and runs its loop: one <span className="font-mono">scan_host</span> call for all its targets (nmap when it is installed, Banana's own probes otherwise), which saves every service it identifies. It calls <span className="font-mono">record_service</span> only to correct a service or add one the scan could not name; each of those is announced on <span className="font-mono">discovery.service.found</span> automatically.</li>
        <li>If a service looks suspicious, the discoverer publishes <span className="font-mono">task.sinverguenza</span>, and the Security Investigator (Sinverguenza), subscribed to that topic, looks at that host and port.</li>
        <li>The discoverer's final answer is published on <span className="font-mono">result.discoverer</span>. The Health Inspector (Bellaco) and the Security Investigator (Sinverguenza) subscribe to it, so both start a full check of every host, even when nothing looked wrong.</li>
        <li>Both inspectors publish what they found on <span className="font-mono">result.bellaco</span> and <span className="font-mono">result.sinverguenza</span>.</li>
        <li>When every message is acknowledged and nothing is waiting for you, the run ends and the Reporter writes the report.</li>
      </ol>
      <p className="mt-3 max-w-3xl text-sm text-fg-muted">
        Every subscribed agent's loop is already running, idle, waiting on its own queue - steps 3 and 4 above can
        happen for two different agents at the very same moment. Nothing here is a chain of calls that waits its
        turn; it is several independent loops that happen to react to each other's output. See the timing section
        below for exactly what is, and is not, limited.
      </p>
      <p className="mt-3 text-sm">
        Watch it happen on the <Link className="text-accent-strong hover:underline" to="/ai/map">Map</Link> and read every message on the{' '}
        <Link className="text-accent-strong hover:underline" to="/ai/messages">Messages</Link> page. Change who listens to what on the{' '}
        <Link className="text-accent-strong hover:underline" to="/ai/agents">Agents</Link> page.
      </p>

      <h2 className="mt-8 text-lg font-semibold">Part 3: timing and concurrency</h2>
      <p className="mt-2 max-w-3xl text-sm text-fg-muted">
        "Concurrent" does not mean "unlimited." Agents share real, scarce resources - one GPU, one network - so a
        few limits keep everything moving instead of overloading any one of them.
      </p>
      <div className="mt-3 grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        {TIMING_CONCEPTS.map((s) => (
          <Card key={s.title} className="p-4">
            <div className="text-sm font-semibold text-fg">{s.title}</div>
            <p className="mt-2 text-sm text-fg-muted">{s.body}</p>
          </Card>
        ))}
      </div>

      <div className="mt-4 grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        {BUS_CONCEPTS.map((s) => (
          <Card key={s.title} className="p-4">
            <div className="text-sm font-semibold text-fg">{s.title}</div>
            <p className="mt-2 text-sm text-fg-muted">{s.body}</p>
          </Card>
        ))}
      </div>

      <div className="mt-4"><MatchTester /></div>

      {agents.data && (
        <Card className="mt-4 p-4">
          <div className="text-sm font-medium">Who listens to what right now</div>
          <table className="mt-2 w-full text-left text-sm">
            <thead>
              <tr className="text-fg-muted">
                <th className="py-1 font-medium">Agent</th>
                <th className="py-1 font-medium">Subscribes to</th>
                <th className="py-1 font-medium">May publish to</th>
              </tr>
            </thead>
            <tbody>
              {agents.data.map((a) => (
                <tr key={a.id} className="border-t border-line">
                  <td className="py-1.5">{agentLabel(a)} <span className="font-mono text-xs text-fg-muted">{a.name}</span></td>
                  <td className="py-1.5 font-mono text-xs">{a.subscribes.join(', ') || '-'}</td>
                  <td className="py-1.5 font-mono text-xs">{a.publishes.join(', ') || '-'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}

      <h2 className="mt-8 text-lg font-semibold">Part 4: the harness at work, tools and guardrails</h2>
      <p className="mt-2 max-w-3xl text-sm text-fg-muted">
        A model cannot run anything. It can only ask for a tool by name, with arguments. The harness decides
        whether to allow that and does the work, so the model is the first of several layers, and the least trusted. A
        request meets these steps in order, and the first one to refuse ends the call; the model is told why and can try
        something else.
      </p>
      <ol className="mt-3 grid gap-3 md:grid-cols-2">
        {TOOL_GATES.map((g, i) => (
          <li key={g.title}>
            <Card className="h-full p-4">
              <div className="text-sm font-semibold text-fg">{i + 1}. {g.title}</div>
              <p className="mt-2 text-sm text-fg-muted">{g.body}</p>
            </Card>
          </li>
        ))}
      </ol>
      <Card className="mt-3 p-4">
        {stopped ? (
          <p className="text-sm">
            A real one from your history: in{' '}
            <Link className="text-accent-strong hover:underline" to={`/ai/runs/${stopped.stopped_run_id}`}>run #{stopped.stopped_run_id}</Link>
            , the model asked for <span className="font-mono">{stopped.name}</span> with{' '}
            <span className="font-mono">{JSON.stringify(stopped.stopped_request)}</span> and was stopped:{' '}
            <span className="text-red-600">{stopped.stopped_reason}</span>
          </p>
        ) : (
          <p className="text-sm text-fg-muted">
            No call has been stopped yet. When one is, it appears here with the reason.
          </p>
        )}
        <p className="mt-2 text-sm text-fg-muted">
          Each tool&apos;s card on the{' '}
          <Link className="text-accent-strong hover:underline" to="/ai/tools">Agent harness</Link>{' '}
          page says where it runs and what limits it, and "Try a call" walks a call you write through these steps
          without running anything.
        </p>
      </Card>

      <h2 className="mt-8 text-lg font-semibold">A real run: the messages</h2>
      {!run && (
        <p className="mt-2 text-sm text-fg-muted">
          No finished run yet. <Link className="text-accent-strong hover:underline" to="/ai">Start one</Link> and it will be replayed here.
        </p>
      )}
      {run && (
        <>
          <Card className="mt-3 p-4">
            <p className="text-sm text-fg-muted">
              Run #{run.id} on {run.targets.join(', ')}: {messages?.length ?? 0} bus messages.{' '}
              <Link className="text-accent-strong hover:underline" to="/ai/messages">Open the message log</Link>
            </p>
            <ol className="mt-3 flex flex-col gap-2 text-sm">
              {messages?.map((m, i) => (
                <li key={m.id} className="flex gap-3">
                  <span className="w-6 shrink-0 text-right font-mono text-fg-muted">{i + 1}</span>
                  <span>
                    {explainMessage(m)} <span className="text-fg-muted">&ldquo;{messageText(m).slice(0, 120)}&rdquo;</span>
                  </span>
                </li>
              ))}
              {messages?.length === 0 && <li className="text-fg-muted">This run predates the message bus.</li>}
            </ol>
          </Card>

          <h2 className="mt-8 text-lg font-semibold">A real run: inside each agent&apos;s loop</h2>
          <Card className="mt-3 p-4">
            <p className="text-sm text-fg-muted">
              Used <span className="font-mono">{run.model}</span> and took {run.steps.length} steps.{' '}
              <Link className="text-accent-strong hover:underline" to={`/ai/runs/${run.id}`}>Open the full trace</Link>
            </p>
            <ol className="mt-3 flex flex-col gap-2 text-sm">
              {run.steps.map((step) => (
                <li key={step.idx} className="flex gap-3">
                  <span className="w-6 shrink-0 text-right font-mono text-fg-muted">{step.idx + 1}</span>
                  <span>{explainStep(step)}</span>
                </li>
              ))}
            </ol>
            {run.summary && <p className="mt-3 border-t border-line pt-3 text-sm">{run.summary}</p>}
          </Card>
        </>
      )}

      <h2 className="mt-8 text-lg font-semibold">Glossary</h2>
      <Card className="mt-3 divide-y divide-line">
        {GLOSSARY.map(([term, text]) => (
          <div key={term} className="flex flex-wrap gap-x-4 px-4 py-2.5 text-sm">
            <span className="w-32 shrink-0 font-medium">{term}</span>
            <span className="flex-1 text-fg-muted">{text}</span>
          </div>
        ))}
      </Card>
    </div>
  )
}
