// M12 Demand Forecasting entrypoint: renders multi-horizon (7/15/30/90d) ML inference
// charts, model accuracy metrics, and persisted B2B demand/quarantine views.
import { DemandForecastingView } from './views/DemandForecastingView'

export function M12Page() {
  return <DemandForecastingView />
}
