import { Badge } from '@/components/ui/badge'

interface ScoreBadgeProps {
  score: number
  threshold: number
}

export function ScoreBadge({ score, threshold }: ScoreBadgeProps) {
  const ok = score >= threshold
  return (
    <Badge
      variant="outline"
      className={ok ? 'border-success/40 text-success' : 'border-destructive/40 text-destructive'}
    >
      {score.toFixed(3)}
    </Badge>
  )
}
