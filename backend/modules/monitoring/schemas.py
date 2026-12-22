"""
Esquemas Pydantic para el Centro de Ingesta, Monitoreo y Matriz de Fiscalización
GAMEA Social Monitor — Cumplimiento SDD v1.0.0
"""

import uuid
from datetime import datetime
from typing import Any

from modules.employees.schemas import EmployeeSocialAccountResponse
from pydantic import BaseModel, ConfigDict, Field


class ConnectorConfigItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    platform_name: str = Field(..., description="FACEBOOK o TIKTOK")
    target_account_id: str = Field(default="", description="ID o handle oficial de la página/canal")
    display_name: str = Field(default="", description="Nombre institucional descriptivo")
    access_token: str | None = Field(default=None, description="Token o clave (solo para actualización)")
    api_secret: str | None = Field(default=None, description="Secret o clave de sesión (solo para actualización)")
    has_token: bool = Field(default=False, description="Indica si existe un token configurado")
    has_secret: bool = Field(default=False, description="Indica si existe un secret configurado")
    api_version: str = Field(default="v26.0")
    extraction_mode: str = Field(default="OFFICIAL_API", description="OFFICIAL_API, HYBRID_SCRAPER, MANUAL_ASSISTED")
    rate_limit_per_minute: int = Field(default=60)
    max_posts_per_sync: int = Field(default=25)
    max_comments_per_post: int = Field(default=200)
    is_active: bool = Field(default=True)
    last_sync_at: datetime | None = None
    last_status: str = Field(default="CONFIGURED")
    status_message: str | None = None


class ConnectorConfigsResponse(BaseModel):
    configs: list[ConnectorConfigItem]


class ConnectorConfigUpdateRequest(BaseModel):
    configs: list[ConnectorConfigItem]


class TestConnectionRequest(BaseModel):
    __test__ = False
    platform_name: str
    target_account_id: str | None = None
    access_token: str | None = None
    api_secret: str | None = None
    extraction_mode: str = "OFFICIAL_API"


class TestConnectionResponse(BaseModel):
    __test__ = False
    platform_name: str
    success: bool
    status: str
    message: str
    account_info: dict[str, Any] | None = None



class MonitoredPersonCreate(BaseModel):
    ci: str = Field(..., min_length=4, max_length=50, description="Cédula de Identidad / ID Funcionario")
    first_name: str = Field(..., min_length=2, max_length=100)
    last_name: str = Field(..., min_length=2, max_length=100)
    department: str = Field(default="Secretaría Municipal Central", max_length=150)
    position: str = Field(default="Funcionario Municipal", max_length=150)
    email: str | None = Field(default=None, max_length=150)
    facebook_account: str | None = Field(
        default=None, max_length=1000, description="@handle, username o ID de Facebook; varias separadas por ';'"
    )
    facebook_profile_url: str | None = Field(default=None, max_length=255)
    tiktok_account: str | None = Field(
        default=None, max_length=1000, description="@handle o username de TikTok; varias separadas por ';'"
    )
    tiktok_profile_url: str | None = Field(default=None, max_length=255)


class MonitoredPersonBulkImportRequest(BaseModel):
    raw_text: str = Field(..., description="Texto con formato CSV o JSON de personas a monitorear")
    delimiter: str = Field(default=",", description="Delimitador para CSV (coma, punto y coma o tab)")


class MonitoredPersonBulkImportResponse(BaseModel):
    total_parsed: int
    created_count: int
    updated_count: int
    failed_count: int
    errors: list[str]


class MonitoredPersonResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    ci: str
    first_name: str
    last_name: str
    full_name: str
    department: str
    position: str
    email: str | None
    facebook_account: str | None
    facebook_profile_url: str | None
    tiktok_account: str | None
    tiktok_profile_url: str | None
    social_accounts: list[EmployeeSocialAccountResponse] = Field(
        default_factory=list, description="Todas las cuentas vigentes, la principal de cada red primero"
    )
    status: str
    created_at: datetime


class RunSyncRequest(BaseModel):
    platform: str = Field(default="ALL", description="ALL, FACEBOOK, TIKTOK")
    publication_ids: list[str] | None = Field(default=None, description="Publicaciones específicas a evaluar (UUID o ID externo de Facebook)")
    fetch_new_posts: bool = Field(default=True, description="Buscar publicaciones recientes en las cuentas oficiales")
    max_posts: int = Field(default=10, ge=1, le=50)
    max_comments_per_post: int = Field(
        default=100, ge=0, le=500, description="Tope de comentarios a extraer por publicación (conector FACEBOOK)"
    )


class RunSyncResponse(BaseModel):
    job_id: uuid.UUID
    status: str
    platform: str
    posts_processed: int
    interactions_extracted: int
    matched_interactions: int
    new_interactions_created: int
    execution_time_seconds: float
    details: str


class PostAccountActivity(BaseModel):
    """Lo que hizo una de las cuentas del funcionario en una publicación."""

    account_id: uuid.UUID | None = Field(default=None, description="None si no consta con cuál de sus cuentas interactuó")
    username: str | None = None
    reaction_type: str | None = None
    comment_text: str | None = None
    comment_created_at: datetime | None = None
    shared: bool = False


class AccountActivityTotals(BaseModel):
    """Totales de una cuenta. La suma de todas las cuentas es el total del funcionario."""

    account_id: uuid.UUID | None = Field(default=None, description="None si no consta con cuál de sus cuentas interactuó")
    platform: str
    username: str | None = None
    profile_url: str | None = None
    total_reactions: int = 0
    total_comments: int = 0
    total_shares: int = 0


class ActivityMatrixPersonPost(BaseModel):
    publication_id: uuid.UUID
    platform: str
    external_post_id: str
    post_url: str | None
    post_title: str
    published_at: datetime | None
    reaction_type: str | None = Field(default=None, description="LIKE, LOVE, CARE, HAHA, WOW, SAD, ANGRY o None")
    shared: bool = Field(default=False, description="Indica si el funcionario compartió la publicación")
    comment_text: str | None = None
    comment_created_at: datetime | None = None
    verification_status: str = Field(default="NOT_FOUND", description="CONFIRMED, OBSERVED, API_RESTRICTED, NOT_FOUND")
    epistemic_status_display: str
    capture_source: str | None = Field(default=None, description="Origen de la captura: EXTENSION_AUTO_CAPTURE, SCRAPER, MANUAL, BATCH_PARSE")
    capture_method: str | None = Field(default=None, description="Método: POLLING, MANUAL_IMPORT, EXTENSION_AUTO_CAPTURE, BATCH_PARSE")
    accounts: list[PostAccountActivity] = Field(default_factory=list, description="Desglose por cuenta con actividad")


class ActivityMatrixRow(BaseModel):
    employee_id: str
    full_name: str
    department: str
    position: str
    facebook_handle: str | None
    tiktok_handle: str | None
    total_reactions: int
    total_comments: int
    total_shares: int = Field(default=0, description="Total de veces que compartió")
    has_participated: bool
    accounts: list[AccountActivityTotals] = Field(default_factory=list, description="Desglose por cuenta")
    posts: list[ActivityMatrixPersonPost]


class ActivityMatrixSummary(BaseModel):
    total_monitored_persons: int
    total_participated: int
    total_not_participated: int = Field(default=0, description="Funcionarios sin ninguna interacción")
    participation_percentage: float
    total_reactions: int
    total_comments: int
    total_shares: int = Field(default=0, description="Total de publicaciones compartidas")
    reactions_by_type: dict[str, int]
    total_publications_evaluated: int


class ActivityMatrixResponse(BaseModel):
    summary: ActivityMatrixSummary
    rows: list[ActivityMatrixRow]


class EmployeeActivityVerifyRequest(BaseModel):
    employee_id: str = Field(..., description="C.I. o ID del funcionario municipal")
    publication_id: uuid.UUID = Field(..., description="UUID de la publicación auditada")
    reaction_type: str | None = Field(default=None, description="LIKE, LOVE, CARE, HAHA, WOW, SAD, ANGRY o None")
    shared: bool = Field(default=False, description="Indica si el funcionario compartió la publicación")
    comment_text: str | None = Field(default=None, description="Texto del comentario si lo realizó")
    facebook_account: str | None = Field(default=None, description="Cuenta o link de Facebook para enlazarla de forma permanente")
    verification_status: str = Field(default="DECLARED_CONFIRMED", description="DECLARED_CONFIRMED, VERIFIED_MANUAL, CONFIRMED")
    justification: str = Field(default="Verificación asistida por analista institucional conforme a evidencia observada.")


class EmployeeActivityVerifyResponse(BaseModel):
    success: bool
    message: str
    employee_id: str
    publication_id: uuid.UUID
    reaction_type: str | None = None
    shared: bool = False
    comment_text: str | None = None
    verification_status: str = "DECLARED_CONFIRMED"


class BulkEmployeeActivityVerifyRequest(BaseModel):
    employee_ids: list[str] = Field(..., description="Lista de CIs o IDs de funcionarios")
    publication_id: uuid.UUID = Field(..., description="UUID de la publicación auditada")
    reaction_type: str | None = Field(default=None, description="LIKE, LOVE, CARE, HAHA, WOW, SAD, ANGRY o None")
    shared: bool | None = Field(default=None, description="True/False para modificar compartido, o None para no alterar")
    comment_text: str | None = Field(default=None, description="Texto de comentario o None")
    verification_status: str = Field(default="DECLARED_CONFIRMED")
    justification: str = Field(default="Marcado / fiscalización rápida en lote por analista institucional.")
    clear_reaction: bool = Field(default=False, description="Si es True, remueve la reacción actual")


class BulkEmployeeActivityVerifyResponse(BaseModel):
    success: bool
    message: str
    updated_count: int
    publication_id: uuid.UUID
    employee_ids: list[str]


class MatchedEmployeeItem(BaseModel):
    employee_id: str
    full_name: str
    department: str
    reaction_type: str
    interaction_id: str
    verification_id: str
    match_reason: str | None = Field(
        default=None,
        description="EXACT, TOKENS, FUZZY o HANDLE: cómo se cruzó el nombre pegado contra el padrón",
    )
    match_score: float = Field(default=0.0, description="Puntaje 0..1 del cotejo de nombres")


class ImportReactionsBatchRequest(BaseModel):
    publication_id: uuid.UUID = Field(..., description="UUID de la publicación evaluada")
    raw_text: str = Field(..., description="Texto copiado del diálogo de reacciones de Facebook con los nombres")
    default_reaction_type: str = Field(default="LIKE", description="LIKE, LOVE, CARE, HAHA, WOW, SAD, ANGRY")
    platform: str = Field(default="FACEBOOK")


class ImportReactionsBatchResponse(BaseModel):
    success: bool
    message: str
    publication_id: uuid.UUID
    total_names_parsed: int
    matched_count: int
    unmatched_citizens_count: int
    matched_employees: list[MatchedEmployeeItem]
    unmatched_names: list[str]
    ambiguous_names: list[str] = Field(
        default_factory=list,
        description="Nombres que empatan con más de un funcionario y requieren revisión manual",
    )


class MatchedEmployeeCommentItem(BaseModel):
    employee_id: str
    full_name: str
    department: str
    comment_text: str
    interaction_id: str
    verification_id: str
    match_reason: str | None = None
    match_score: float = 0.0


class ParsedCitizenCommentItem(BaseModel):
    author_name: str
    comment_text: str


class ImportCommentsBatchRequest(BaseModel):
    publication_id: uuid.UUID = Field(..., description="UUID de la publicación evaluada")
    raw_text: str = Field(..., description="Texto copiado de los comentarios de Facebook")
    platform: str = Field(default="FACEBOOK")


class ImportCommentsBatchResponse(BaseModel):
    success: bool
    message: str
    publication_id: uuid.UUID
    total_comments_parsed: int
    matched_count: int
    unmatched_citizens_count: int
    matched_employees: list[MatchedEmployeeCommentItem]
    citizen_comments: list[ParsedCitizenCommentItem]
    ambiguous_names: list[str] = Field(
        default_factory=list,
        description="Nombres que empatan con más de un funcionario y requieren revisión manual",
    )


class ConnectorVariableDetail(BaseModel):
    key: str = Field(..., description="Nombre de la variable en el sistema, ej. FACEBOOK_APP_ID")
    label: str = Field(..., description="Nombre legible del parámetro")
    configured: bool = Field(..., description="Indica si existe un valor real")
    is_mock: bool = Field(default=False, description="Indica si el valor configurado es solo una plantilla/mock")
    masked_value: str = Field(..., description="Valor con máscara de seguridad o indicación de faltante")
    status_badge: str = Field(..., description="CONFIGURADO, MOCK_DEMO, o FALTANTE")
    source: str = Field(default="ENV", description="ENV, DATABASE, o NONE")
    required: bool = Field(default=True)
    description: str = Field(default="")


class MissingDataNotice(BaseModel):
    variable_name: str = Field(..., description="Nombre de la variable faltante")
    impact: str = Field(default="", description="Impacto operativo de la ausencia")
    instructions: str = Field(default="", description="Pasos para resolverlo")
    # Alias tolerados por compatibilidad con clientes existentes
    variable_key: str | None = None
    display_name: str | None = None
    resolution_step: str | None = None


class ConnectorDiagnosticDetail(BaseModel):
    platform_name: str
    display_name: str
    icon_type: str
    api_version: str
    overall_status: str  # "OPERATIONAL", "PARTIAL", "NOT_CONFIGURED"
    status_label: str  # "CONECTADO / OPERATIVO", "CONFIGURACIÓN INCOMPLETA", "FALTA DE DATOS"
    target_account: str
    rate_limit_display: str
    variables: list[ConnectorVariableDetail]
    missing_variables: list[MissingDataNotice]
    has_missing_data: bool
    diagnostic_summary: str
    last_checked_at: str


class ConnectorsDiagnosticResponse(BaseModel):
    connectors: list[ConnectorDiagnosticDetail]
    system_env: str
    all_operational: bool
    total_missing_variables: int


class AutoCapturedReactionItem(BaseModel):
    author_name: str = Field(..., min_length=1, max_length=250)
    profile_url: str | None = Field(default=None, max_length=500)
    reaction_type: str | None = Field(
        default="LIKE", max_length=30, description="Vacío si la extensión no pudo identificar el tipo de reacción"
    )


class AutoCapturedCommentItem(BaseModel):
    author_name: str = Field(..., min_length=1, max_length=250)
    profile_url: str | None = Field(default=None, max_length=500)
    comment_text: str = Field(default="", max_length=4000)
    external_comment_id: str | None = Field(
        default=None, max_length=60, pattern=r"^\d+$", description="ID del comentario en la red social"
    )


class AutoCapturePostRequest(BaseModel):
    publication_id: uuid.UUID | None = Field(default=None, description="UUID de publicación existente (opcional si se envía post_url)")
    post_url: str | None = Field(default=None, max_length=500, description="URL pública del post en Facebook o TikTok")
    external_post_id: str | None = Field(
        default=None, max_length=60, pattern=r"^\d+$", description="ID numérico del post leído de la página"
    )
    post_title: str | None = Field(default=None, max_length=500, description="Título o texto de contexto del post")
    platform: str = Field(default="FACEBOOK", description="FACEBOOK o TIKTOK")
    reactions: list[AutoCapturedReactionItem] = Field(default_factory=list)
    comments: list[AutoCapturedCommentItem] = Field(default_factory=list)


class AutoCapturePostResponse(BaseModel):
    success: bool
    message: str
    publication_id: uuid.UUID
    reactions_received: int
    reactions_matched: int
    comments_received: int
    comments_matched: int
    citizen_comments_saved: int
    matched_employees: list[MatchedEmployeeItem] = Field(default_factory=list)
    matched_comment_employees: list[MatchedEmployeeCommentItem] = Field(default_factory=list)
    unmatched_names: list[str] = Field(default_factory=list)
    ambiguous_names: list[str] = Field(default_factory=list)


class CaptureSourceItem(BaseModel):
    """Origen puede ser: EXTENSION_AUTO_CAPTURE, SCRAPER, MANUAL, BATCH_PARSE, POLLING, WEBHOOK, BACKFILL"""
    name: str = Field(..., description="Nombre del origen de captura")
    icon: str = Field(..., description="Icono representativo (chrome, package, edit3, etc.)")
    color: str = Field(..., description="Color hex para visualización")


class CaptureHistoryItem(BaseModel):
    """Registro de una captura automática para auditoría y historial"""
    id: uuid.UUID = Field(..., description="UUID único del registro de captura")
    captured_at: datetime = Field(..., description="Timestamp de cuándo se realizó la captura")
    platform: str = Field(..., description="Plataforma: FACEBOOK o TIKTOK")
    platform_display: str = Field(..., description="Nombre legible de la plataforma")
    post_url: str | None = Field(default=None, description="URL de la publicación")
    post_title: str | None = Field(default=None, description="Título o extracto del post")
    publication_id: uuid.UUID | None = Field(default=None, description="ID de publicación en el sistema")
    capture_source: str = Field(..., description="Origen: EXTENSION_AUTO_CAPTURE, SCRAPER, MANUAL, BATCH_PARSE, POLLING, WEBHOOK, BACKFILL")
    capture_method: str = Field(..., description="Método: POLLING, MANUAL_IMPORT, EXTENSION_AUTO_CAPTURE, BATCH_PARSE, WEBHOOK, BACKFILL")
    source_platform_id: uuid.UUID | None = Field(default=None, description="ID de la cuenta de plataforma")
    interaction_count: int = Field(default=0, description="Total de interacciones capturadas")
    reaction_count: int = Field(default=0, description="Total de reacciones")
    comment_count: int = Field(default=0, description="Total de comentarios")
    employee_matched_count: int = Field(default=0, description="Funcionarios identificados en la captura")
    status: str = Field(..., description="Estado: COMPLETED, FAILED, RUNNING, PENDING")


class CaptureHistoryResponse(BaseModel):
    total_captures: int
    total_interactions: int
    total_reactions: int
    total_comments: int
    total_matched_employees: int
    capture_sources: list[CaptureSourceItem]
    captures: list[CaptureHistoryItem] = Field(default_factory=list)
