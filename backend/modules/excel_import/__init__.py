"""
Módulo de importación segura desde Excel para GAMEA Social Monitor.
Permite incorporar datos históricos sin alterar tablas productivas.
"""

from modules.excel_import.models import (
    ExcelImportJob,
    ExcelImportRecord,
    ExcelImportPublication,
    ExcelImportInteraction,
    ExcelMigrationSummary
)
from modules.excel_import.router import router

__all__ = [
    "ExcelImportJob",
    "ExcelImportRecord",
    "ExcelImportPublication",
    "ExcelImportInteraction",
    "ExcelMigrationSummary",
    "router"
]
