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
    accent: 'border-red-200 bg-red-50/70 text-red-900',
    ring: 'ring-2 ring-red-500',
    key: 'critical_count',
  },
  {
    status: 'ELEVATED',
    label: 'Elevated Risk',
    accent: 'border-amber-200 bg-amber-50/70 text-amber-900',
    ring: 'ring-2 ring-amber-500',
    key: 'elevated_count',
  },
  {
    status: 'SAFE',
    label: 'Safe Coverage',
    accent: 'border-emerald-200 bg-emerald-50/70 text-emerald-900',
    ring: 'ring-2 ring-emerald-500',
    key: 'safe_count',
  },
  {
    status: 'UNAVAILABLE',
    label: 'Lead Time Unavailable',
    accent: 'border-slate-200 bg-slate-100/80 text-slate-800',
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
            className="text-left focus:outline-none"
          >
            <Card className={`transition-all ${cfg.accent} ${isSelected ? cfg.ring : ''}`}>
              <CardContent className="p-4">
                <p className="text-xs font-semibold uppercase tracking-wide opacity-80">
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
