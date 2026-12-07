// M14 Predictive Planner entrypoint: combines ML demand forecasts with live stock and
// supplier lead times (showing UNAVAILABLE when missing) to flag replenishment risks.
import { PredictivePlannerView } from './views/PredictivePlannerView'

export function M14Page() {
  return <PredictivePlannerView />
}
