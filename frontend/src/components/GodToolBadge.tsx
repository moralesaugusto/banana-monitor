/** Marks an agent that holds god_shell, so the tool is never on unnoticed. */
export function GodToolBadge() {
  return (
    <span
      title="This agent can run any command on every host it can log in to (god_shell)."
      className="rounded-full bg-red-600 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-white"
    >
      god tool on
    </span>
  )
}
