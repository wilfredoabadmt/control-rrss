"""
Models for Excel Import - Migración de datos de interacciones desde Excel
Sistema de importación segura de datos normalizados desde archivo Excel
"""

import uuid
from datetime import datetime
from typing import Optional

from database import Base, TimestampMixin, UUIDPrimaryKeyMixin, utc_now
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship


class ExcelImportJob(Base, TimestampMixin, UUIDPrimaryKeyMixin):
    """
    Registro de trabajo de importación desde archivo Excel.
    Trazabilidad completa de la importación para auditoría.
    """
    __tablename__ = "excel_import_jobs"

    filename: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
        comment="Nombre del archivo Excel importado"
    )
    file_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        comment="Hash SHA-256 del archivo para verificación de integridad"
    )
    total_rows: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="Número total de filas procesadas"
    )
    processed_rows: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
        comment="Número de filas procesadas exitosamente"
    )
    failed_rows: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
        comment="Número de filas con errores"
    )
    status: Mapped[str] = mapped_column(
        String(50),
        default="PENDING",
        nullable=False,
        comment="Estado: PENDING, IN_PROGRESS, COMPLETED, FAILED"
    )
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="Timestamp de inicio del procesamiento"
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="Timestamp de finalización"
    )
    error_summary: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Resumen de errores si los hubo"
    )

    # Relaciones
    import_records: Mapped[list["ExcelImportRecord"]] = relationship(
        "ExcelImportRecord",
        back_populates="import_job",
        cascade="all, delete-orphan"
    )


class ExcelImportRecord(Base, TimestampMixin):
    """
    Registro individual de fila importada desde Excel.
    Cada fila del archivo Excel corresponde a un registro aquí.
    """
    __tablename__ = "excel_import_records"

    import_job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("excel_import_jobs.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    original_row_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="Número de fila original en el archivo Excel"
    )

    # Personal identification
    employee_full_name: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
        comment="Nombre completo del funcionario"
    )
    # Note: In production, this should map to actual employee_id from employees table
    # For now, we store a reference that can be matched later

    # Publication data
    publication_date: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        comment="Fecha de publicación del contenido"
    )
    facebook_post_url: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
        comment="URL del post de Facebook"
    )
    tiktok_post_url: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
        comment="URL del post de TikTok"
    )

    # Facebook engagement data
    facebook_like: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
        default=None,
        comment="Reacción de Like en Facebook (SI=True, NO=False)"
    )
    facebook_comment: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
        default=None,
        comment="Reacción de Comentar en Facebook (SI=True, NO=False)"
    )
    facebook_share: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
        default=None,
        comment="Reacción de Compartir en Facebook (SI=True, NO=False)"
    )
    facebook_total: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="Total de interacciones en Facebook"
    )

    # TikTok engagement data
    tiktok_like: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
        default=None,
        comment="Reacción de Like en TikTok (SI=True, NO=False)"
    )
    tiktok_comment: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
        default=None,
        comment="Reacción de Comentar en TikTok (SI=True, NO=False)"
    )
    tiktok_share: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
        default=None,
        comment="Reacción de Compartir en TikTok (SI=True, NO=False)"
    )
    tiktok_total: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="Total de interacciones en TikTok"
    )

    # Month grouping
    month_period: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        comment="Mes del periodo de reporte"
    )

    # Processing metadata
    is_processed: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
        comment="Indica si la fila fue procesada exitosamente"
    )
    error_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Mensaje de error si la procesación falló"
    )

    # Source tracking
    source_file_record_id: Mapped[int] = mapped_column(
        Integer,
        nullable=True,
        comment="ID numérico del registro en el archivo fuente (columna 'n')"
    )

    # Relaciones
    import_job: Mapped["ExcelImportJob"] = relationship(
        "ExcelImportJob",
        back_populates="import_records"
    )


class ExcelImportPublication(Base, UUIDPrimaryKeyMixin):
    """
    Publicación creada a partir de datos importados desde Excel.
    Conecta datos del Excel con el modelo de publicaciones existente.
    """
    __tablename__ = "excel_import_publications"

    excel_import_record_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("excel_import_records.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
        comment="Referencia al registro de importación origen"
    )
    platform: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        comment="Plataforma: FACEBOOK o TIKTOK"
    )
    external_post_id: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        comment="ID externo del post"
    )
    post_url: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
        comment="URL del post"
    )
    total_engagement: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="Total de interacciones"
    )

    # Timestamp
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
        comment="Timestamp de captura"
    )

    # Relaciones
    excel_import_record: Mapped["ExcelImportRecord"] = relationship(
        "ExcelImportRecord"
    )


class ExcelImportInteraction(Base, TimestampMixin):
    """
    Interacción creada a partir de datos importados desde Excel.
    Registra likes, comentarios y compartidos de la exportación.
    """
    __tablename__ = "excel_import_interactions"

    publication_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("excel_import_publications.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Publicación a la que pertenece la interacción"
    )
    interaction_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        comment="Tipo: LIKE, COMMENT, SHARE"
    )
    platform: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        comment="Plataforma: FACEBOOK, TIKTOK"
    )
    is_positive: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
        comment="TRUE para 'SI', FALSE para 'NO', NULL para desconocido"
    )
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
        comment="Timestamp de captura"
    )

    # Relaciones
    publication: Mapped["ExcelImportPublication"] = relationship(
        "ExcelImportPublication"
    )

    __table_args__ = (
        # Índice para búsquedas eficientes
        # No unique constraint here as we allow multiple interactions per publication
    )


class ExcelMigrationSummary(Base):
    """
    Resumen estadístico de la migración desde Excel.
    Vista materializada para reportes rápidos.
    """
    __tablename__ = "excel_migration_summaries"

    id = 1  # Singleton table
    import_job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("excel_import_jobs.id", ondelete="CASCADE"),
        nullable=False,
        unique=True
    )
    unique_employees: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="Número de empleados únicos"
    )
    total_facebook_publications: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="Total de publicaciones de Facebook"
    )
    total_tiktok_publications: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="Total de publicaciones de TikTok"
    )
    total_interactions_imported: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="Total de interacciones importadas"
    )
    fb_positive_interactions: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="Interacciones positivas de Facebook"
    )
    tt_positive_interactions: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="Interacciones positivas de TikTok"
    )
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False
    )

    import_job: Mapped["ExcelImportJob"] = relationship(
        "ExcelImportJob"
    )