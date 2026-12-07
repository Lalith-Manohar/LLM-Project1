"""API routes module initialization.

Mounts all domain FastAPI routers (M01–M18, SYS-01–SYS-04, setup, and experimental
forecasting) under the `/api/v1` prefix configured in `app/main.py`.
"""

from fastapi import APIRouter
from app.api.routes import alerts
from app.api.routes import analytics
from app.api.routes import anomalies
from app.api.routes import audit
from app.api.routes import categories
from app.api.routes import customers
from app.api.routes import demo_users
from app.api.routes import finance
from app.api.routes import forecast
from app.api.routes import experimental_forecast
from app.api.routes import intelligence
from app.api.routes import inventory
from app.api.routes import lifecycle
from app.api.routes import m12_forecast
from app.api.routes import m14_planner
from app.api.routes import orders
from app.api.routes import products
from app.api.routes import purchase_orders
from app.api.routes import reports
from app.api.routes import returns
from app.api.routes import sales
from app.api.routes import seasonality
from app.api.routes import setup
from app.api.routes import shipping
from app.api.routes import simulator
from app.api.routes import suppliers

api_router = APIRouter()
api_router.include_router(setup.router)
api_router.include_router(forecast.router)
api_router.include_router(m12_forecast.router)
api_router.include_router(m12_forecast.quarantine_router)
api_router.include_router(m14_planner.router)
api_router.include_router(experimental_forecast.router)
api_router.include_router(inventory.router)
api_router.include_router(categories.router)
api_router.include_router(customers.router)
api_router.include_router(demo_users.router)
api_router.include_router(products.router)
api_router.include_router(suppliers.router)
api_router.include_router(sales.router)
api_router.include_router(orders.router)
api_router.include_router(purchase_orders.purchase_orders_router)
api_router.include_router(purchase_orders.procurement_settings_router)
api_router.include_router(simulator.router)
api_router.include_router(analytics.router)
api_router.include_router(intelligence.router)
api_router.include_router(anomalies.anomalies_router)
api_router.include_router(anomalies.anomaly_settings_router)
api_router.include_router(alerts.router)
api_router.include_router(audit.router)
api_router.include_router(reports.router)
api_router.include_router(lifecycle.intelligence_router)
api_router.include_router(lifecycle.settings_router)
api_router.include_router(seasonality.router)
api_router.include_router(returns.returns_router)
api_router.include_router(returns.returns_intelligence_router)
api_router.include_router(finance.invoices_router)
api_router.include_router(finance.credit_notes_router)
api_router.include_router(finance.refunds_router)
api_router.include_router(finance.finance_router)
api_router.include_router(finance.finance_settings_router)
api_router.include_router(shipping.router)
