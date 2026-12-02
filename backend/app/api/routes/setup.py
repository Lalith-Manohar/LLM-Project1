"""Local-only MySQL First-Time Setup Wizard FastAPI routes (/api/v1/setup)."""

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.schemas.setup import (
    ConfigureDatabaseResponse,
    CreateDatabaseInput,
    CreateDatabaseResponse,
    MigrateDatabaseResponse,
    MySQLConnectionInput,
    SetupStatusResponse,
    TestConnectionResponse,
    VerifyDatabaseResponse,
)
from app.services import setup_service

LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost", "testclient"}


def require_local_setup_access(request: Request) -> None:
    host = request.client.host if request.client else None
    if host not in LOCAL_HOSTS:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Database setup endpoints are restricted to local host access.",
        )


router = APIRouter(
    prefix="/setup",
    tags=["Setup (Local MySQL Wizard)"],
    dependencies=[Depends(require_local_setup_access)],
)


@router.get("/status", response_model=SetupStatusResponse)
def get_setup_status():
    return setup_service.get_setup_status()


@router.post("/test-connection", response_model=TestConnectionResponse)
def test_mysql_connection(payload: MySQLConnectionInput):
    return setup_service.test_connection(payload)


@router.post("/create-database", response_model=CreateDatabaseResponse)
def create_mysql_database(payload: CreateDatabaseInput):
    try:
        return setup_service.create_database(payload)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Failed to create database: {str(exc).splitlines()[0][:200]}",
        ) from exc


@router.post("/configure", response_model=ConfigureDatabaseResponse)
def configure_mysql_database(payload: MySQLConnectionInput):
    try:
        return setup_service.configure_database(payload)
    except ConnectionError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc


@router.post("/migrate", response_model=MigrateDatabaseResponse)
def migrate_mysql_database():
    try:
        return setup_service.run_migrations()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Migration failed: {str(exc).splitlines()[0][:200]}",
        ) from exc


@router.post("/verify", response_model=VerifyDatabaseResponse)
def verify_mysql_database():
    try:
        return setup_service.verify_database()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database verification failed: {str(exc).splitlines()[0][:200]}",
        ) from exc
