import { NavLink, Outlet } from 'react-router-dom'
import { useAiModeSettings } from '../../api/aiMode'

const TABS = [
  { to: '/ai/knowledge', label: 'Browse' },
  { to: '/ai/knowledge/map', label: 'Map' },
  { to: '/ai/knowledge/settings', label: 'Settings' },
  { to: '/ai/knowledge/learn', label: 'How it works' },
]

/** Tabs over the knowledge base pages. With it switched off, the map and the explanation have nothing to
 * show, so only Browse (which says it is off) and Settings (which turns it on) are offered. */
export function KnowledgeHub() {
  const { data: settings } = useAiModeSettings()
  const on = settings?.knowledge_base_enabled ?? true
  return (
    <>
      <nav aria-label="Knowledge sections" className="mb-5 flex gap-5 border-b border-line">
        {TABS.filter((tab) => on || tab.label === 'Browse' || tab.label === 'Settings').map((tab) => (
          <NavLink
            key={tab.to}
            to={tab.to}
            end
            className={({ isActive }) =>
              `-mb-px border-b-2 px-1 pb-2 text-sm ${
                isActive ? 'border-accent font-medium text-fg' : 'border-transparent text-fg-muted hover:text-fg'
              }`
            }
          >
            {tab.label}
          </NavLink>
        ))}
      </nav>
      <Outlet />
    </>
  )
}
