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
    accent: 'border-rose-200/90 bg-rose-50/70 text-rose-900 dark:border-rose-900/60 dark:bg-rose-950/35 dark:text-rose-200',
    ring: 'ring-2 ring-rose-500',
    key: 'critical_count',
  },
  {
    status: 'ELEVATED',
    label: 'Elevated Risk',
    accent: 'border-amber-200/90 bg-amber-50/70 text-amber-900 dark:border-amber-900/60 dark:bg-amber-950/35 dark:text-amber-200',
    ring: 'ring-2 ring-amber-500',
    key: 'elevated_count',
  },
  {
    status: 'SAFE',
    label: 'Safe Coverage',
    accent: 'border-emerald-200/90 bg-emerald-50/70 text-emerald-900 dark:border-emerald-900/60 dark:bg-emerald-950/35 dark:text-emerald-200',
    ring: 'ring-2 ring-emerald-500',
    key: 'safe_count',
  },
  {
    status: 'UNAVAILABLE',
    label: 'Lead Time Unavailable',
    accent: 'border-slate-200/90 bg-slate-100/80 text-slate-800 dark:border-slate-700/80 dark:bg-slate-800/60 dark:text-slate-200',
    ring: 'ring-2 ring-slate-500',
    key: 'unavailable_count',
  },
]

export function PlannerKpiCards({
  summary,
  activeFilter,
  onSelectFilter,
}: PlannerKpiCardsProps) {
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      {KPI_CONFIG.map((cfg) => {
        const isSelected = activeFilter === cfg.status
        const count = summary ? summary[cfg.key] : 0
        return (
          <button
            key={cfg.status}
            type="button"
            onClick={() => onSelectFilter(isSelected ? '' : cfg.status)}
            className="rounded-xl text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
          >
            <Card className={`transition-all duration-150 hover:-translate-y-0.5 hover:shadow-card-hover ${cfg.accent} ${isSelected ? cfg.ring : ''}`}>
              <CardContent className="p-4">
                <p className="text-[11px] font-semibold uppercase tracking-wider opacity-80">
                  {cfg.label}
                </p>
                <p className="mt-1 text-3xl font-bold tabular-nums">{count}</p>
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
