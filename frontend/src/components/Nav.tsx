import { NavLink } from 'react-router-dom'

import { cn } from '@/lib/utils'

const linkClass = ({ isActive }: { isActive: boolean }) =>
  cn(
    'rounded-md px-2.5 py-1 text-[0.8125rem] text-muted-foreground transition-colors hover:bg-muted hover:text-foreground',
    isActive && 'bg-muted font-medium text-foreground'
  )

export default function Nav() {
  return (
    <nav className="flex items-center gap-1">
      <NavLink to="/chat" className={linkClass}>
        ChatAI
      </NavLink>
      <NavLink to="/emergency" className={linkClass}>
        EmergencyAI
      </NavLink>
    </nav>
  )
}
