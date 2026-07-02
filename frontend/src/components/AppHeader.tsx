import { Plus, Sparkles } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Separator } from '@/components/ui/separator'
import { ThemeToggle } from '@/components/theme-toggle'
import Nav from '@/components/Nav'

interface AppHeaderProps {
  actionLabel?: string
  onAction?: () => void
  actionDisabled?: boolean
}

export default function AppHeader({ actionLabel, onAction, actionDisabled }: AppHeaderProps) {
  return (
    <header className="flex h-14 shrink-0 items-center gap-2 border-b px-4">
      <h1 className="flex items-center gap-2 text-[0.9375rem] font-semibold tracking-tight">
        <span className="flex size-6 items-center justify-center rounded-md bg-lex text-lex-foreground">
          <Sparkles size={14} fill="currentColor" />
        </span>
        AralGPT
      </h1>
      <Separator orientation="vertical" className="h-4" />
      <Nav />
      <div className="ml-auto flex items-center gap-1">
        <ThemeToggle />
        {onAction && (
          <Button variant="secondary" size="sm" onClick={onAction} disabled={actionDisabled}>
            <Plus size={14} />
            {actionLabel}
          </Button>
        )}
      </div>
    </header>
  )
}
