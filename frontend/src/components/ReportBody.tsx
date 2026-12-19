import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

/** Reference tables of a run report: long, and only needed to look something up. */
const DETAILS = new Set([
  'Networks',
  'Devices',
  'Vulnerabilities and security',
  'Patch status',
  'Performance and health',
  'Services by host',
  'Active alerts',
  'Needs attention',
  'Critical and high findings',
])

const LEVEL: Record<string, string> = {
  Urgent: 'bg-red-600 text-white',
  Soon: 'bg-orange-200 text-orange-950 dark:bg-orange-900 dark:text-orange-100',
  Later: 'bg-fg-subtle/20 text-fg',
}

function Text({ children }: { children: string }) {
  return (
    <Markdown
      remarkPlugins={[remarkGfm]}
      components={{
        strong: ({ children: word }) =>
          typeof word === 'string' && word in LEVEL ? (
            <span className={`mr-1 inline-block rounded-md px-2 py-0.5 text-xs font-semibold ${LEVEL[word]}`}>{word}</span>
          ) : (
            <strong>{word}</strong>
          ),
        table: ({ children: rows }) => (
          <div className="overflow-x-auto">
            <table>{rows}</table>
          </div>
        ),
      }}
    >
      {/* The badge needs no colon after it. */}
      {children.replace(/^- \*\*(Urgent|Soon|Later)\*\*: /gm, '- **$1** ')}
    </Markdown>
  )
}

/** A report that starts with its problems shows its tables folded, so the first screen is what matters. Any
 * other report (an agent wrote all of it) is shown as it is. */
export function ReportBody({ content }: { content: string }) {
  const sections = content.split(/^(?=## )/m)
  const folds = content.includes('## Main problems')
  return (
    <div className="report-body mt-4 text-[15px] leading-relaxed text-fg">
      {sections.map((section, i) => {
        const title = /^## (.+)/.exec(section)?.[1].trim() ?? ''
        if (!folds || !DETAILS.has(title)) return <Text key={i}>{section}</Text>
        const body = section.slice(section.indexOf('\n') + 1)
        const rows = body.split('\n').filter((l) => l.startsWith('| ')).length - (body.match(/^\|-/gm)?.length ?? 0)
        return (
          <details key={i} className="border-b border-line">
            <summary className="cursor-pointer py-3 font-semibold">
              {title}
              {rows > 0 && <span className="ml-2 font-normal text-fg-muted">{rows}</span>}
            </summary>
            <div className="pb-4 text-sm">
              <Text>{body}</Text>
            </div>
          </details>
        )
      })}
    </div>
  )
}
