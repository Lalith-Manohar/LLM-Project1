import { Card, CardContent } from '@/components/shared'
import type { PlannerRecommendationsSummary, RiskStatus } from '../types'

interface PlannerKpiCardsProps {
  summary: PlannerRecommendationsSummary | null
  activeFilter: RiskStatus | ''
  onSelectFilter: (status: RiskStatus | '') => void
}

const KPI_CONFIG: {
  status: RiskStatus
  label: string
  accent: string
  ring: string
  key: keyof Pick<
    PlannerRecommendationsSummary,
    'critical_count' | 'elevated_count' | 'safe_count' | 'unavailable_count'
  >
}[] = [
  {
    status: 'CRITICAL',
    label: 'Critical Risk',
    accent: 'border-rose-200/90 bg-rose-50/70 text-rose-900 dark:border-rose-900/60 dark:bg-rose-950/30 dark:text-rose-200',
    ring: 'ring-2 ring-rose-500',
    key: 'critical_count',
  },
  {
    status: 'ELEVATED',
    label: 'Elevated Risk',
    accent: 'border-amber-200/90 bg-amber-50/70 text-amber-900 dark:border-amber-900/60 dark:bg-amber-950/30 dark:text-amber-200',
    ring: 'ring-2 ring-amber-500',
    key: 'elevated_count',
  },
  {
    status: 'SAFE',
    label: 'Safe Coverage',
    accent: 'border-emerald-200/90 bg-emerald-50/70 text-emerald-900 dark:border-emerald-900/60 dark:bg-emerald-950/30 dark:text-emerald-200',
    ring: 'ring-2 ring-emerald-500',
    key: 'safe_count',
  },
  {
    status: 'UNAVAILABLE',
    label: 'Lead Time Unavailable',
    accent: 'border-zinc-200/90 bg-zinc-100/80 text-zinc-800 dark:border-[#2c2f38] dark:bg-[#1b1d22] dark:text-zinc-200',
    ring: 'ring-2 ring-zinc-500',
    key: 'unavailable_count',
  },
]

export function PlannerKpiCards({
  summary,
  activeFilter,
  onSelectFilter,
}: PlannerKpiCardsProps) {
  return (
    <div className="grid gap-3.5 sm:grid-cols-2 lg:grid-cols-4">
      {KPI_CONFIG.map((cfg) => {
        const isSelected = activeFilter === cfg.status
        const count = summary ? summary[cfg.key] : 0
        return (
          <button
            key={cfg.status}
            type="button"
            onClick={() => onSelectFilter(isSelected ? '' : cfg.status)}
            className="rounded-lg text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
          >
            <Card className={`transition-all duration-150 hover:-translate-y-0.5 hover:shadow-card-hover ${cfg.accent} ${isSelected ? cfg.ring : ''}`}>
              <CardContent className="p-4">
                <p className="text-[11px] font-semibold uppercase tracking-wider opacity-80">
                  {cfg.label}
                </p>
                <p className="mt-1 text-2xl font-bold tabular-nums">{count}</p>
                <p className="mt-1 text-[11px] opacity-75">
                  {isSelected ? 'Click to clear filter' : 'Click to filter table'}
                </p>
              </CardContent>
            </Card>
          </button>
        )
      })}
    </div>
  )
}
