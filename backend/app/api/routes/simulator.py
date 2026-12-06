"""M11 Stage A Procurement Simulator FastAPI route (/api/v1/simulator)."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.provenance import RequestProvenance, get_request_provenance
from app.db.session import get_db
from app.schemas.simulator import SimulatorCalculateRequest, SimulatorCalculateResponse
from app.services.simulator_service import (
    SimulatorNotFoundError,
    SimulatorValidationError,
    m11_simulator_service,
)

router = APIRouter(prefix="/simulator", tags=["Procurement Simulator"])


@router.post(
    "/calculate",
    response_model=SimulatorCalculateResponse,
    summary="Calculate stateless procurement simulation (M11)",
)
def calculate_procurement_simulation(
    payload: SimulatorCalculateRequest,
    _provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
) -> SimulatorCalculateResponse:
    """Stateless what-if procurement calculation reusing M02, M09, and M12."""
    try:
        return m11_simulator_service.calculate(db, payload)
    except SimulatorNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except SimulatorValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))
