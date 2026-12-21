# Excel Migration Router
# Módulo de importación segura de datos de Excel para GAMEA Social Monitor

from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Dict, Any
import uuid

from database import get_db
from modules.excel_import.models import (
    ExcelImportJob,
    ExcelImportRecord,
    ExcelMigrationSummary
)

router = APIRouter(prefix="/excel-import", tags=["Excel Import"])

@router.get("/jobs", response_model=List[Dict[str, Any]])
async def list_import_jobs(db: AsyncSession = Depends(get_db)):
    """List all Excel import jobs."""
    # Implementation would query ExcelImportJob table
    return []

@router.get("/summary", response_model=Dict[str, Any])
async def get_migration_summary(db: AsyncSession = Depends(get_db)):
    """Get the latest migration summary."""
    # Implementation would return latest ExcelMigrationSummary
    return {
        "status": "ready",
        "message": "Sistema listo para recibir datos de Excel sin afectar producción"
    }
