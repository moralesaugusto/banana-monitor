import { useState, type ReactNode } from 'react'
import { Link, NavLink, useLocation } from 'react-router-dom'
import { useHealth } from '../api/health'
import { BananaLogo } from './BananaLogo'
import {
  AlertsIcon,
  ChevronDownIcon,
  ChevronRightIcon,
  DashboardIcon,
  DevicesIcon,
  DiscoveryIcon,
  EventsIcon,
  InfoIcon,
  InsightsIcon,
  IntegrationsIcon,
  KnowledgeIcon,
  LogsIcon,
  MapIcon,
  NetworksIcon,
  PulseDot,
  ReportsIcon,
  ServicesIcon,
  SettingsIcon,
  SidebarIcon,
  SparkIcon,
  ToolsIcon,
} from './icons'

type IconType = (props: { className?: string }) => ReactNode

interface NavLeaf {
  to: string
  label: string
  icon: IconType
  end?: boolean
}

interface NavSection {
  label: string
  icon: IconType
  /** The first one is the page the section itself opens. */
  pages: NavLeaf[]
  advanced?: NavLeaf[]
}

const SECTIONS: NavSection[] = [
  { label: 'Overview', icon: DashboardIcon, pages: [{ to: '/', label: 'Overview', icon: DashboardIcon, end: true }] },
  {
    label: 'Network',
    icon: NetworksIcon,
    pages: [
      { to: '/devices', label: 'Devices', icon: DevicesIcon },
      { to: '/services', label: 'Services', icon: ServicesIcon },
      { to: '/discovery', label: 'Discovery', icon: DiscoveryIcon },
      { to: '/network-map', label: 'Network map', icon: MapIcon },
      { to: '/networks', label: 'Networks', icon: NetworksIcon },
    ],
  },
  {
    label: 'Reports',
    icon: ReportsIcon,
    pages: [
      { to: '/reports', label: 'Reports', icon: ReportsIcon },
      { to: '/alerts', label: 'Alerts', icon: AlertsIcon },
      { to: '/events', label: 'Events', icon: EventsIcon },
    ],
  },
  {
    label: 'AI',
    icon: SparkIcon,
    pages: [
      { to: '/ai/workflow', label: 'Workflow', icon: MapIcon },
      { to: '/ai/agents', label: 'Agents', icon: InsightsIcon },
      { to: '/ai/runs', label: 'Run history', icon: EventsIcon },
      { to: '/ai/knowledge', label: 'Knowledge', icon: KnowledgeIcon },
    ],
    advanced: [
      { to: '/ai', label: 'Single run', icon: SparkIcon, end: true },
      { to: '/ai/messages', label: 'Messages', icon: LogsIcon },
      { to: '/ai/bus', label: 'Bus', icon: LogsIcon },
      { to: '/ai/map', label: 'Agent map', icon: MapIcon },
      { to: '/ai/tools', label: 'Agent harness', icon: ToolsIcon },
      { to: '/ai/learn', label: 'How it works', icon: InfoIcon },
    ],
  },
  {
    label: 'Settings',
    icon: SettingsIcon,
    pages: [
      { to: '/system', label: 'General', icon: SettingsIcon },
      { to: '/ai/config', label: 'AI', icon: SparkIcon },
      { to: '/integrations', label: 'Credentials & Keys', icon: IntegrationsIcon },
      { to: '/about/audit', label: 'Audit log', icon: LogsIcon },
      { to: '/about', label: 'About', icon: InfoIcon, end: true },
    ],
  },
]

const isOn = (page: NavLeaf, pathname: string) =>
  pathname === page.to || (!page.end && pathname.startsWith(`${page.to}/`))

function linkClasses(isActive: boolean, collapsed: boolean): string {
  return `group relative flex items-center gap-3 rounded-control px-3 py-2 text-sm transition-colors ${
    collapsed ? 'justify-center px-0' : ''
  } ${
    isActive
      ? 'bg-accent-soft font-medium text-fg'
      : 'text-fg-muted hover:bg-fg-subtle/10 hover:text-fg'
  }`
}

function Leaf({ item }: { item: NavLeaf }) {
  return (
    <NavLink to={item.to} end={item.end} className={({ isActive }) => `${linkClasses(isActive, false)} ml-4 py-1.5`}>
      <item.icon className="h-[18px] w-[18px] shrink-0" />
      <span className="truncate">{item.label}</span>
    </NavLink>
  )
}

/** The pages few people need daily, behind one toggle; open by itself while one of them is shown. */
function Advanced({ pages }: { pages: NavLeaf[] }) {
  const { pathname } = useLocation()
  const [openByHand, setOpenByHand] = useState<boolean | null>(null)
  const open = openByHand ?? pages.some((page) => isOn(page, pathname))
  return (
    <>
      <button
        type="button"
        aria-expanded={open}
        className="ml-4 flex items-center gap-3 rounded-control px-3 py-1.5 text-sm text-fg-muted hover:bg-fg-subtle/10 hover:text-fg"
        onClick={() => setOpenByHand(!open)}
      >
        <ToolsIcon className="h-[18px] w-[18px] shrink-0" />
        Advanced
        <span className="ml-auto text-fg-subtle">{open ? <ChevronDownIcon /> : <ChevronRightIcon />}</span>
      </button>
      {open && pages.map((page) => <Leaf key={page.to} item={page} />)}
    </>
  )
}

/** A section is a link to its main page; its other pages show while you are in it. */
function Section({ section, collapsed }: { section: NavSection; collapsed: boolean }) {
  const { pathname } = useLocation()
  const active = [...section.pages, ...(section.advanced ?? [])].some((page) => isOn(page, pathname))
  const single = section.pages.length === 1
  return (
    <div className="flex flex-col gap-0.5">
      <Link
        to={section.pages[0].to}
        title={collapsed ? section.label : undefined}
        aria-label={section.label}
        aria-current={single && active ? 'page' : undefined}
        className={linkClasses(active && (single || collapsed), collapsed)}
      >
        <section.icon className={`h-[18px] w-[18px] shrink-0 ${active ? 'text-fg' : 'text-fg-muted group-hover:text-fg'}`} />
        {!collapsed && <span className={active ? 'font-medium text-fg' : undefined}>{section.label}</span>}
      </Link>
      {active && !single && !collapsed && (
        <>
          {section.pages.map((page) => (
            <Leaf key={page.to} item={page} />
          ))}
          {section.advanced && <Advanced pages={section.advanced} />}
        </>
      )}
    </div>
  )
}

function ScopeBox({ collapsed }: { collapsed: boolean }) {
  const { data, isError, isLoading } = useHealth()
  const ok = !isError && !isLoading && data?.status === 'ok'
  const text = isLoading ? 'Checking platform…' : ok ? 'Platform healthy' : 'Platform unreachable'
  return (
    <div
      className={`flex items-center gap-2 rounded-control border border-line px-3 py-2.5 text-sm text-fg-muted ${collapsed ? 'justify-center px-0' : ''}`}
      title={text}
    >
      <PulseDot ok={ok} />
      {!collapsed && <span className="truncate">{text}</span>}
    </div>
  )
}

/** The left rail: a collapse toggle, five sections, then the platform status. */
export function Sidebar({
  collapsed,
  onToggleCollapsed,
  mobileOpen,
  onNavigate,
}: {
  collapsed: boolean
  onToggleCollapsed: () => void
  mobileOpen: boolean
  onNavigate: () => void
}) {
  return (
    <aside
      aria-label="Main navigation"
      className={`fixed inset-y-0 left-0 z-40 flex shrink-0 flex-col overflow-y-auto border-r border-line bg-surface transition-[width,transform] md:sticky md:inset-auto md:top-3 md:m-3 md:mr-0 md:h-[calc(100vh-1.5rem)] md:translate-x-0 md:rounded-card md:border ${
        collapsed ? 'md:w-16' : 'md:w-60'
      } w-60 ${mobileOpen ? 'translate-x-0' : '-translate-x-full'}`}
    >
      <div className={`flex items-center px-3 pt-4 ${collapsed ? 'flex-col gap-2' : 'justify-between'}`}>
        <Link to="/" aria-label="Banana home" className="flex items-center gap-2 px-2">
          <BananaLogo size={28} />
          {!collapsed && <span className="text-[15px] font-semibold tracking-tight">Banana</span>}
        </Link>
        <button
          type="button"
          onClick={onToggleCollapsed}
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          className="hidden h-8 w-8 items-center justify-center rounded-control text-fg-muted hover:bg-fg-subtle/10 hover:text-fg md:flex"
        >
          <SidebarIcon className="h-[18px] w-[18px]" />
        </button>
      </div>

      <nav
        // Only following a link closes the mobile menu, not opening Advanced.
        onClick={(event) => (event.target as Element).closest('a') && onNavigate()}
        className="mt-4 flex flex-1 flex-col gap-1 px-3 pb-3"
      >
        {SECTIONS.map((section) => (
          <Section key={section.label} section={section} collapsed={collapsed} />
        ))}
      </nav>
      <div className="px-3 pb-3">
        <ScopeBox collapsed={collapsed} />
      </div>
    </aside>
  )
}
