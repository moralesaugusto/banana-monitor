import { Link } from 'react-router-dom'
import type { AiRunSummary } from '../../api/aiMode'

/** How a finished run went, in one sentence, with a link to the report it made. */
export function RunResult({ run }: { run: AiRunSummary }) {
  if (!run.result) return null
  return (
    <>
      {run.result}
      {run.report_id && (
        <>
          {' '}
          <Link className="whitespace-nowrap text-accent-strong hover:underline" to={`/reports?report=${run.report_id}`}>
            Open the report
          </Link>
        </>
      )}
    </>
  )
}
