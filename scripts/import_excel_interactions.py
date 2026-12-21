#!/usr/bin/env python
"""
Importador idempotente del Excel normalizado de interacciones (Imagen Corporativa)
hacia la base de datos PostgreSQL de GAMEA Social Monitor.

- No inventa datos: el Excel sólo declara SI/NO por tipo (Like, Comentar, Compartir).
  Los comentarios se registran sin texto (content_text NULL) y sin hora exacta
  (external_created_at NULL); la fila de origen queda en InteractionEvidence.
- Idempotente: cada interacción usa un external_interaction_id determinista
  (prefijo `xls_`) y se omite si ya existe; además detecta interacciones ya
  capturadas por Meta/sync con el mismo funcionario, publicación y tipo para
  no duplicarlas (sólo agrega la verificación si faltara).
- Publicaciones: reutiliza publicaciones existentes por ID exacto o forma
  canónica (misma lógica que PublicationService.canonical_post_key).
- Funcionarios: empareja por nombre normalizado contra el padrón existente;
  si falta y se permite, crea un funcionario con identificador determinista
  `EMP-XLS-<hash>` y documento AUTO-XLS-<hash> cifrado (mismo patrón del
  EmployeePayrollImporter).

Uso:
  python scripts/import_excel_interactions.py --excel "DAtos_Normalizados_Img_Coorporativa.xlsx" --dry-run
  python scripts/import_excel_interactions.py --excel "DAtos_Normalizados_Img_Coorporativa.xlsx"
  python scripts/import_excel_interactions.py --excel "..." --database-url "postgresql://user:pass@host:5432/db"
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import re
import sys
import unicodedata
import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

IMPORT_USER_ID = "EXCEL_BULK_IMPORTER"
ADVISORY_LOCK_KEY = 748392017
VALID_INTERACTION_TYPES = ("LIKE", "COMMENT", "SHARE")
YES_VALUES = {"SI", "SÍ", "1", "X", "TRUE", "VERDADERO", "YES"}
NO_VALUES = {"", "NO", "0", "FALSE", "N", "NO APLICA", "N/A", "NONE"}
REQUIRED_TABLES = {
    "employees",
    "social_platforms",
    "publications",
    "interactions",
    "interaction_evidences",
    "verifications",
    "audit_events",
}


# ---------------------------------------------------------------------------
# Normalización y utilidades de parseo
# ---------------------------------------------------------------------------


def norm_text(value: Any) -> str:
    """Minúsculas, sin acentos, sin signos y con espacios colapsados."""
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = re.sub(r"[^A-Za-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def _clean_header(col: Any) -> str:
    raw = str(col or "").replace("\ufeff", "").strip()
    return norm_text(raw).replace(" ", "_")


def _flag_is_yes(raw: str) -> tuple[bool, str]:
    """Devuelve (es_si, valor_normalizado). Valores desconocidos cuentan como NO."""
    norm = norm_text(raw).upper()
    return norm in {norm_text(v).upper() for v in YES_VALUES}, norm


def _flag_is_known(raw: str) -> bool:
    norm = norm_text(raw).upper()
    yes = {norm_text(v).upper() for v in YES_VALUES}
    no = {norm_text(v).upper() for v in NO_VALUES}
    return norm in yes or norm in no


def split_url_cell(raw: Any) -> tuple[str, str]:
    """Separa la URL (primera línea) de la etiqueta 'ENLACE n, RED' (segunda línea)."""
    lines = [ln.strip() for ln in str(raw or "").replace("\r", "\n").split("\n") if ln.strip()]
    if not lines:
        return "", ""
    first = lines[0].strip().strip("\"'").strip()
    if first and not re.match(r"^https?://", first, re.I):
        if re.match(r"^(?:www\.)?[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+(?:/.*)?$", first):
            first = "https://" + first
    label = " | ".join(lines[1:]) if len(lines) > 1 else ""
    return first, label


def classify_platform(url: str) -> str | None:
    if not url:
        return None
    host = (urlparse(url).netloc or "").lower().split("@")[-1].split(":")[0]
    if host == "tiktok.com" or host.endswith(".tiktok.com"):
        return "TIKTOK"
    if host in {"facebook.com", "fb.com", "fb.me", "fb.watch"} or host.endswith(
        ".facebook.com"
    ) or host.endswith(".fb.watch"):
        return "FACEBOOK"
    return None


def _fit_external_id(ext_id: str) -> str:
    if len(ext_id) <= 100:
        return ext_id
    return f"post_{hashlib.sha1(ext_id.encode('utf-8')).hexdigest()[:24]}"


def parse_post_id(url: str, platform: str) -> str | None:
    """
    Extrae el external_post_id replicando las reglas de PublicationService.import_from_url
    (más soporte de pfbid en story_fbid/fbid, que el Excel incluye).
    Devuelve None si la URL no identifica un post (ej. https://www.facebook.com/).
    """
    if not url:
        return None
    parsed = urlparse(url)
    path = parsed.path or "/"
    query = parse_qs(parsed.query or "")

    if platform == "FACEBOOK":
        m_share = re.search(r"/share/(?:[pvr]/)?([A-Za-z0-9_-]+)", path)
        if m_share:
            return _fit_external_id(f"fb_share_{m_share.group(1)}")
        m_posts = re.search(r"/(?:posts|videos|reel|reels|photos)/(pfbid[A-Za-z0-9]+|[0-9]+)", path, re.I)
        if m_posts:
            return _fit_external_id(m_posts.group(1))
        for qkey in ("story_fbid", "fbid"):
            val = (query.get(qkey) or [""])[0].strip()
            if re.fullmatch(r"pfbid[A-Za-z0-9]+|[0-9]+", val, re.I):
                return _fit_external_id(val)
        val_v = (query.get("v") or [""])[0].strip()
        if re.fullmatch(r"[0-9]+", val_v):
            return _fit_external_id(val_v)
    elif platform == "TIKTOK":
        m_video = re.search(r"/video/([0-9]+)", path)
        if m_video:
            return _fit_external_id(m_video.group(1))

    # Fallback: último segmento no vacío del path (4..60 caracteres), igual que el sistema
    segments = [seg for seg in path.split("/") if seg]
    if segments:
        last_seg = segments[-1]
        generic = {
            "posts", "reel", "reels", "videos", "video", "photos", "photo",
            "share", "watch", "story.php", "index.php", "explore", "tag",
        }
        if last_seg.lower() not in generic and 4 <= len(last_seg) <= 60:
            prefix = "fb_share_" if platform == "FACEBOOK" and "/share/" in path else "post_"
            return _fit_external_id(f"{prefix}{last_seg}")
    return None


def detect_media_type(platform: str, url: str) -> str:
    low = (url or "").lower()
    if platform == "TIKTOK":
        return "VIDEO"
    if "/reel/" in low or "/reels/" in low or "/share/r/" in low:
        return "REEL"
    if "/videos/" in low or "/share/v/" in low or "watch/?v=" in low or "fb.watch/" in low:
        return "VIDEO"
    return "POST"


def build_external_interaction_id(
    platform: str, external_post_id: str, employee_norm: str, interaction_type: str
) -> str:
    post_hash = hashlib.sha1(f"{platform}|{external_post_id}".encode()).hexdigest()[:10]
    emp_hash = hashlib.sha1(employee_norm.encode()).hexdigest()[:10]
    safe = re.sub(r"[^A-Za-z0-9]+", "", external_post_id)[:20] or "post"
    return f"xls_{platform[:2].lower()}_{safe}_{post_hash}_{emp_hash}_{interaction_type.lower()}"


def _parse_date(raw: Any, row_number: int) -> datetime:
    text = str(raw or "").strip()
    if not text:
        raise ValueError(f"Fila {row_number}: 'Fecha de Publicación' vacía.")
    ts = pd.to_datetime(text, errors="coerce")
    if pd.isna(ts):
        raise ValueError(f"Fila {row_number}: fecha inválida '{text}'.")
    py_dt = ts.to_pydatetime()
    if py_dt.tzinfo is not None:
        py_dt = py_dt.astimezone(UTC)
    return datetime(py_dt.year, py_dt.month, py_dt.day, tzinfo=UTC)


def _to_number(raw: Any) -> float | None:
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        return float(text.replace(",", "."))
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Estructuras parseadas
# ---------------------------------------------------------------------------


@dataclass
class ParsedPublication:
    platform: str
    external_post_id: str
    post_url: str
    published_at: datetime
    media_type: str
    source_rows: list[int] = field(default_factory=list)
    source_dates: list[str] = field(default_factory=list)


@dataclass
class ParsedInteraction:
    platform: str
    external_post_id: str
    external_interaction_id: str
    interaction_type: str
    employee_norm: str
    employee_full_name: str
    flag_column: str
    reaction_type: str | None
    post_url: str
    post_cell_label: str
    reclassified_from_column: str | None = None
    source_rows: list[int] = field(default_factory=list)
    source_dates: list[str] = field(default_factory=list)
    source_months: list[str] = field(default_factory=list)


@dataclass
class ParsedWorkbook:
    file_path: Path
    file_name: str
    file_sha256: str
    sheet: str
    total_rows: int
    employees: dict[str, str]  # nombre normalizado -> nombre tal cual Excel
    employee_row_counts: Counter[str]
    publications: dict[tuple[str, str], ParsedPublication]
    interactions: dict[tuple[str, str, str, str], ParsedInteraction]
    anomalies: dict[str, Any]


# ---------------------------------------------------------------------------
# Lectura del Excel
# ---------------------------------------------------------------------------


COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "full_name": ("nombre_completo", "funcionario", "nombre"),
    "date": ("fecha_de_publicacion", "fecha_publicacion"),
    "post_facebook": ("post_facebook",),
    "fb_like": ("fb_like", "fb_me_gusta"),
    "fb_comment": ("fb_comentar", "fb_comentario", "fb_comment"),
    "fb_share": ("fb_compartir", "fb_share"),
    "post_tiktok": ("post_tiktok",),
    "tt_like": ("tt_like",),
    "tt_comment": ("tt_comentar", "tt_comentario", "tt_comment"),
    "tt_share": ("tt_compartir", "tt_share"),
    "observaciones": ("observaciones",),
    "month": ("mes",),
    "total_fb": ("total_fb",),
    "total_tt": ("total_tt",),
}


def _resolve_columns(columns: list[str]) -> dict[str, str]:
    available = {_clean_header(c): c for c in columns}
    resolved: dict[str, str] = {}
    for logical, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in available:
                resolved[logical] = available[alias]
                break
    required = [
        "full_name", "date", "post_facebook", "fb_like", "fb_comment", "fb_share",
        "post_tiktok", "tt_like", "tt_comment", "tt_share",
    ]
    missing = [logical for logical in required if logical not in resolved]
    if missing:
        raise ValueError(
            "El Excel no contiene las columnas requeridas: "
            + ", ".join(missing)
            + f". Columnas detectadas: {sorted(available)}"
        )
    return resolved


def parse_workbook(excel_path: Path, sheet_name: str) -> ParsedWorkbook:
    raw_bytes = excel_path.read_bytes()
    file_sha = hashlib.sha256(raw_bytes).hexdigest()

    df = pd.read_excel(excel_path, sheet_name=sheet_name, dtype=str, keep_default_na=False)
    df.columns = [str(c).strip() for c in df.columns]
    cols = _resolve_columns(list(df.columns))

    employees: dict[str, str] = {}
    employee_rows: Counter[str] = Counter()
    publications: dict[tuple[str, str], ParsedPublication] = {}
    interactions: dict[tuple[str, str, str, str], ParsedInteraction] = {}

    anomalies: dict[str, Any] = {
        "base_url_rows": [],
        "base_url_skipped_interactions": 0,
        "invalid_url_cells": [],
        "reclassified_rows": [],
        "reclassified_interactions": 0,
        "unknown_flag_values": [],
        "rows_without_any_flag": 0,
        "no_tt_url_but_tt_flag_no": 0,
        "tt_url_without_tt_flags": [],
        "total_column_mismatches": [],
        "duplicate_occurrences_removed": 0,
        "deduplicated_groups": 0,
        "cross_date_duplicate_occurrences": 0,
    }

    def get_row(idx: int, logical: str) -> str:
        col = cols.get(logical)
        if not col:
            return ""
        return str(df.at[idx, col] if df.at[idx, col] is not None else "").strip()

    def register_publication(platform: str, ext_id: str, url: str, pub_dt: datetime, row_num: int, date_iso: str) -> ParsedPublication:
        key = (platform, ext_id)
        pub = publications.get(key)
        if pub is None:
            pub = ParsedPublication(
                platform=platform,
                external_post_id=ext_id,
                post_url=url[:500],
                published_at=pub_dt,
                media_type=detect_media_type(platform, url),
            )
            publications[key] = pub
        else:
            if pub_dt < pub.published_at:
                pub.published_at = pub_dt
        if row_num not in pub.source_rows:
            pub.source_rows.append(row_num)
        if date_iso not in pub.source_dates:
            pub.source_dates.append(date_iso)
        return pub

    def register_interaction(
        *,
        platform: str,
        ext_id: str,
        interaction_type: str,
        employee_norm: str,
        flag_column: str,
        post_url: str,
        post_cell_label: str,
        row_num: int,
        date_iso: str,
        month_raw: str,
        reclassified_from: str | None,
    ) -> None:
        key = (platform, ext_id, employee_norm, interaction_type)
        existing = interactions.get(key)
        if existing is not None:
            anomalies["duplicate_occurrences_removed"] += 1
            if row_num not in existing.source_rows:
                existing.source_rows.append(row_num)
            if date_iso not in existing.source_dates:
                existing.source_dates.append(date_iso)
                anomalies["cross_date_duplicate_occurrences"] += 1
            if month_raw and month_raw not in existing.source_months:
                existing.source_months.append(month_raw)
            return
        interactions[key] = ParsedInteraction(
            platform=platform,
            external_post_id=ext_id,
            external_interaction_id=build_external_interaction_id(platform, ext_id, employee_norm, interaction_type),
            interaction_type=interaction_type,
            employee_norm=employee_norm,
            employee_full_name=employees[employee_norm],
            flag_column=flag_column,
            reaction_type="LIKE" if interaction_type == "LIKE" else None,
            post_url=post_url[:500],
            post_cell_label=post_cell_label,
            reclassified_from_column=reclassified_from,
            source_rows=[row_num],
            source_dates=[date_iso],
            source_months=[month_raw] if month_raw else [],
        )

    # Estructura de columnas por sección de plataforma
    sections = [
        {
            "platform": "FACEBOOK",
            "url_key": "post_facebook",
            "flags": {
                "LIKE": "fb_like",
                "COMMENT": "fb_comment",
                "SHARE": "fb_share",
            },
            "total_key": "total_fb",
            "flag_prefix": "FB",
        },
        {
            "platform": "TIKTOK",
            "url_key": "post_tiktok",
            "flags": {
                "LIKE": "tt_like",
                "COMMENT": "tt_comment",
                "SHARE": "tt_share",
            },
            "total_key": "total_tt",
            "flag_prefix": "TT",
        },
    ]

    for idx in range(len(df)):
        row_num = idx + 2  # fila real de Excel (encabezado en fila 1)
        full_name_raw = re.sub(r"\s+", " ", get_row(idx, "full_name")).strip()
        if not full_name_raw:
            raise ValueError(f"Fila {row_num}: 'Nombre Completo' vacío.")
        emp_norm = norm_text(full_name_raw)
        if not emp_norm:
            raise ValueError(f"Fila {row_num}: nombre inválido '{full_name_raw}'.")
        employees.setdefault(emp_norm, full_name_raw)
        employee_rows[emp_norm] += 1

        pub_dt = _parse_date(get_row(idx, "date"), row_num)
        date_iso = pub_dt.date().isoformat()
        mes_raw = get_row(idx, "month")
        row_has_yes = False

        for section in sections:
            platform = section["platform"]
            url_raw = get_row(idx, section["url_key"])
            url, label = split_url_cell(url_raw)
            if not url:
                # Sin URL: sólo interesa detectar banderas SI huérfanas como anomalía
                for itype, flag_key in section["flags"].items():
                    raw_flag = get_row(idx, flag_key)
                    is_yes, _ = _flag_is_yes(raw_flag)
                    if is_yes:
                        anomalies["invalid_url_cells"].append(
                            {
                                "row": row_num,
                                "column": section["url_key"],
                                "reason": "bandera SI sin URL de publicación",
                                "platform_section": platform,
                                "interaction_type": itype,
                            }
                        )
                        anomalies["base_url_skipped_interactions"] += 1
                continue

            detected_platform = classify_platform(url)
            if detected_platform is None:
                anomalies["invalid_url_cells"].append(
                    {"row": row_num, "column": section["url_key"], "value": url, "reason": "URL no reconocida"}
                )
                for itype, flag_key in section["flags"].items():
                    is_yes, _ = _flag_is_yes(get_row(idx, flag_key))
                    if is_yes:
                        anomalies["base_url_skipped_interactions"] += 1
                continue

            ext_id = parse_post_id(url, detected_platform)
            reclassified_from: str | None = None
            if ext_id and detected_platform != platform:
                # URL de TikTok en la columna de Facebook (o viceversa): se reclasifica
                # usando las banderas de la sección donde fue declarada.
                reclassified_from = section["url_key"]
                anomalies["reclassified_rows"].append(
                    {
                        "row": row_num,
                        "column": section["url_key"],
                        "url": url,
                        "detected_platform": detected_platform,
                        "employee": full_name_raw,
                        "date": date_iso,
                    }
                )

            # Validación de columnas Total (informativa)
            if "total_key" in cols:
                total_declared = _to_number(get_row(idx, section["total_key"]))
                si_count_section = sum(
                    1 for flag_key in section["flags"].values()
                    if _flag_is_yes(get_row(idx, flag_key))[0]
                )
                if total_declared is not None and abs(total_declared - si_count_section) > 0.01:
                    anomalies["total_column_mismatches"].append(
                        {
                            "row": row_num,
                            "column": section["total_key"],
                            "declared": total_declared,
                            "computed": si_count_section,
                        }
                    )

            if ext_id is None:
                # URL base sin identificador de post (ej. https://www.facebook.com/)
                skipped_here = 0
                for itype, flag_key in section["flags"].items():
                    is_yes, _ = _flag_is_yes(get_row(idx, flag_key))
                    if is_yes:
                        skipped_here += 1
                        anomalies["base_url_skipped_interactions"] += 1
                anomalies["base_url_rows"].append(
                    {
                        "row": row_num,
                        "column": section["url_key"],
                        "url": url,
                        "employee": full_name_raw,
                        "date": date_iso,
                        "flags_si_count": skipped_here,
                        "other_column_had_valid_url": bool(get_row(idx, "post_tiktok" if platform == "FACEBOOK" else "post_facebook").strip()),
                    }
                )
                continue

            pub_dt_local = pub_dt
            register_publication(detected_platform, ext_id, url, pub_dt_local, row_num, date_iso)

            flags_found_in_section = 0
            for itype, flag_key in section["flags"].items():
                raw_flag = get_row(idx, flag_key)
                if raw_flag and not _flag_is_known(raw_flag):
                    anomalies["unknown_flag_values"].append(
                        {"row": row_num, "column": flag_key, "value": raw_flag}
                    )
                is_yes, _ = _flag_is_yes(raw_flag)
                if not is_yes:
                    continue
                flags_found_in_section += 1
                row_has_yes = True
                register_interaction(
                    platform=detected_platform,
                    ext_id=ext_id,
                    interaction_type=itype,
                    employee_norm=emp_norm,
                    flag_column=flag_key,
                    post_url=url,
                    post_cell_label=label,
                    row_num=row_num,
                    date_iso=date_iso,
                    month_raw=mes_raw,
                    reclassified_from=reclassified_from,
                )
                if reclassified_from:
                    anomalies["reclassified_interactions"] += 1

            if platform == "TIKTOK":
                raw_tt_flags = [get_row(idx, k).strip() for k in section["flags"].values()]
                if flags_found_in_section == 0 and not any(raw_tt_flags):
                    # URL de TikTok presente pero las tres banderas TT están vacías
                    anomalies["tt_url_without_tt_flags"].append(
                        {
                            "row": row_num,
                            "url": url,
                            "employee": full_name_raw,
                            "date": date_iso,
                            "total_tt": get_row(idx, "total_tt"),
                        }
                    )

        # Anomalía informativa: banderas TT presentes sin URL de TikTok
        tt_url_present = bool(get_row(idx, "post_tiktok").strip())
        if not tt_url_present:
            tt_flags = [get_row(idx, k).strip().upper() for k in ("tt_like", "tt_comment", "tt_share")]
            if any(tt_flags):
                anomalies["no_tt_url_but_tt_flag_no"] += 1

        if not row_has_yes:
            anomalies["rows_without_any_flag"] += 1

    anomalies["deduplicated_groups"] = sum(
        1 for it in interactions.values() if len(it.source_rows) > 1
    )
    anomalies["tt_url_without_tt_flags_count"] = len(anomalies["tt_url_without_tt_flags"])
    anomalies["base_url_rows_count"] = len(anomalies["base_url_rows"])
    anomalies["reclassified_rows_count"] = len(anomalies["reclassified_rows"])
    anomalies["total_column_mismatches_count"] = len(anomalies["total_column_mismatches"])
    anomalies["invalid_url_cells_count"] = len(anomalies["invalid_url_cells"])
    anomalies["cross_date_duplicate_groups"] = sum(
        1 for it in interactions.values() if len(set(it.source_dates)) > 1
    )

    return ParsedWorkbook(
        file_path=excel_path,
        file_name=excel_path.name,
        file_sha256=file_sha,
        sheet=sheet_name,
        total_rows=int(len(df)),
        employees=employees,
        employee_row_counts=employee_rows,
        publications=publications,
        interactions=interactions,
        anomalies=anomalies,
    )


# ---------------------------------------------------------------------------
# Reporte base (modo dry-run / resumen del Excel)
# ---------------------------------------------------------------------------


def build_parsed_summary(parsed: ParsedWorkbook) -> dict[str, Any]:
    by_platform_type: dict[str, dict[str, int]] = {}
    for it in parsed.interactions.values():
        by_platform_type.setdefault(it.platform, {}).setdefault(it.interaction_type, 0)
        by_platform_type[it.platform][it.interaction_type] += 1

    used_pub_keys = {(it.platform, it.external_post_id) for it in parsed.interactions.values()}
    pubs_by_platform = Counter(pub.platform for pub in parsed.publications.values())
    used_pubs_by_platform = Counter(platform for platform, _ in used_pub_keys)
    unused_pubs = [
        {
            "platform": pub.platform,
            "external_post_id": pub.external_post_id,
            "post_url": pub.post_url,
        }
        for key, pub in parsed.publications.items()
        if key not in used_pub_keys
    ]

    return {
        "excel": {
            "file_name": parsed.file_name,
            "file_sha256": parsed.file_sha256,
            "sheet": parsed.sheet,
            "total_data_rows": parsed.total_rows,
        },
        "employees_in_excel": [
            {
                "full_name": parsed.employees[norm],
                "normalized_name": norm,
                "rows": parsed.employee_row_counts[norm],
            }
            for norm in sorted(parsed.employees, key=lambda n: (-parsed.employee_row_counts[n], n))
        ],
        "publications_detected": {
            "total": len(parsed.publications),
            "by_platform": dict(pubs_by_platform),
            "with_declared_interactions": len(used_pub_keys),
            "with_declared_interactions_by_platform": dict(used_pubs_by_platform),
            "without_interactions_skipped": len(unused_pubs),
            "without_interactions_detail": unused_pubs,
        },
        "interactions_declared_unique": {
            "total": len(parsed.interactions),
            "by_platform_type": {
                plat: {t: by_platform_type[plat].get(t, 0) for t in VALID_INTERACTION_TYPES}
                for plat in sorted(by_platform_type)
            },
        },
        "anomalies": parsed.anomalies,
    }


def _print_parsed_summary(summary: dict[str, Any]) -> None:
    excel = summary["excel"]
    print("=" * 78)
    print("RESUMEN DE LECTURA DEL EXCEL")
    print("=" * 78)
    print(f"Archivo        : {excel['file_name']}")
    print(f"SHA-256        : {excel['file_sha256']}")
    print(f"Hoja           : {excel['sheet']}  |  filas de datos: {excel['total_data_rows']}")
    print(f"Funcionarios   : {len(summary['employees_in_excel'])} nombres distintos")
    pubs = summary["publications_detected"]
    print(f"Publicaciones  : {pubs['total']} URLs válidas -> {pubs['with_declared_interactions']} con interacciones"
          f" ({pubs['with_declared_interactions_by_platform']}); {pubs['without_interactions_skipped']} sin interacciones se omiten")
    inter = summary["interactions_declared_unique"]
    print(f"Interacciones únicas (semánticas): {inter['total']}")
    for plat, counts in inter["by_platform_type"].items():
        print(f"  - {plat}: LIKE={counts.get('LIKE', 0)} COMMENT={counts.get('COMMENT', 0)} SHARE={counts.get('SHARE', 0)}")
    an = summary["anomalies"]
    print("Anomalías / reglas aplicadas:")
    print(f"  - Filas con URL base sin ID de post (omitidas): {an.get('base_url_rows_count', 0)}"
          f" -> {an.get('base_url_skipped_interactions', 0)} interacciones SI no importables")
    print(f"  - Celdas URL inválidas: {an.get('invalid_url_cells_count', 0)}")
    print(f"  - Filas con URL de TikTok en columna Facebook (reclasificadas a TikTok): {an.get('reclassified_rows_count', 0)}"
          f" -> {an.get('reclassified_interactions', 0)} interacciones")
    print(f"  - Duplicados semánticos removidos: {an.get('duplicate_occurrences_removed', 0)}"
          f" (grupos con duplicados: {an.get('deduplicated_groups', 0)}, grupos en fechas distintas: {an.get('cross_date_duplicate_groups', 0)})")
    print(f"  - Filas con URL TikTok pero sin banderas TT: {an.get('tt_url_without_tt_flags_count', 0)}")
    print(f"  - Filas con banderas TT en NO sin URL TikTok: {an.get('no_tt_url_but_tt_flag_no', 0)}")
    print(f"  - Descuadres Total FB/TT vs suma de SI: {an.get('total_column_mismatches_count', 0)}")
    print(f"  - Valores de bandera desconocidos: {len(an.get('unknown_flag_values', []))}")


# ---------------------------------------------------------------------------
# Capa de base de datos
# ---------------------------------------------------------------------------


def configure_backend_environment(database_url: str | None) -> str | None:
    """Aplica --database-url antes de importar config/database. Devuelve URL async."""
    # Evita el eco de SQLAlchemy (DEBUG=true en .env) y mantiene limpio el reporte CLI
    os.environ["DEBUG"] = "false"
    if not database_url:
        from config import settings

        return settings.DATABASE_URL

    raw = database_url.strip()
    if raw.startswith("postgres://"):
        raw = "postgresql://" + raw[len("postgres://"):]
    if raw.startswith("postgresql://"):
        async_url = raw.replace("postgresql://", "postgresql+asyncpg://", 1)
        sync_url = raw.replace("postgresql://", "postgresql+psycopg2://", 1)
        host = (urlparse(raw).hostname or "localhost")
        os.environ["POSTGRES_SERVER"] = host
    elif raw.startswith("postgresql+asyncpg://"):
        async_url = raw
        sync_url = raw.replace("postgresql+asyncpg://", "postgresql+psycopg2://", 1)
        os.environ["POSTGRES_SERVER"] = urlparse(async_url).hostname or "localhost"
    elif raw.startswith("sqlite+aiosqlite://") or raw.startswith("sqlite://"):
        async_url = raw.replace("sqlite://", "sqlite+aiosqlite://", 1) if raw.startswith("sqlite://") else raw
        sync_url = async_url.replace("sqlite+aiosqlite://", "sqlite://", 1)
        os.environ["POSTGRES_SERVER"] = "localhost"
    else:
        raise ValueError(
            f"URL de base de datos no soportada: {raw[:30]}... "
            "Use postgresql://usuario:clave@host:puerto/basedatos"
        )
    os.environ["DATABASE_URL"] = async_url
    os.environ["DATABASE_URL_SYNC"] = sync_url
    return async_url


def mask_database_url(url: str) -> str:
    return re.sub(r"(://[^:/@]+):[^@]*@", r"\1:***@", url or "")


def _build_evidence_payload(
    parsed: ParsedWorkbook,
    it: ParsedInteraction,
    pub: ParsedPublication,
    employee_id: str,
) -> tuple[str, str]:
    payload = {
        "source": "EXCEL_NORMALIZADO_IMAGEN_CORPORATIVA",
        "file_name": parsed.file_name,
        "file_sha256": parsed.file_sha256,
        "sheet": parsed.sheet,
        "source_rows": sorted(it.source_rows),
        "source_dates": sorted(it.source_dates),
        "source_months": it.source_months,
        "employee_excel_name": it.employee_full_name,
        "employee_normalized_name": it.employee_norm,
        "employee_id": employee_id,
        "platform": it.platform,
        "external_post_id": it.external_post_id,
        "post_url": it.post_url,
        "post_cell_label": it.post_cell_label,
        "publication_date_utc": pub.published_at.isoformat(),
        "interaction_type": it.interaction_type,
        "flag_column": it.flag_column,
        "flag_value": "SI",
        "reclassified_from_column": it.reclassified_from_column,
        "notes": (
            "Interacción declarada como 'SI' en el Excel normalizado institucional. "
            "El Excel no suministra texto de comentario, hora exacta ni identificador "
            "de usuario en la red social; no se inventan esos datos."
        ),
    }
    content = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
    return content, content_hash


def _verification_explanation(
    parsed: ParsedWorkbook,
    it: ParsedInteraction,
    employee_id: str,
    *,
    mode: str,
    existing_interaction_id: str | None = None,
) -> str:
    type_label = {"LIKE": "Me gusta (LIKE)", "COMMENT": "Comentario (COMMENT)", "SHARE": "Compartido (SHARE)"}[
        it.interaction_type
    ]
    rows_txt = ", ".join(str(r) for r in sorted(it.source_rows))
    reclass_txt = ""
    if it.reclassified_from_column:
        reclass_txt = (
            f" URL de {it.platform} registrada en la columna '{it.reclassified_from_column}' "
            f"y reclasificada a {it.platform}."
        )
    if mode == "semantic_existing":
        return (
            f"Interacción {type_label} ya registrada en el sistema (ID {existing_interaction_id}) "
            f"y corroborada como 'SI' en el Excel normalizado '{parsed.file_name}' "
            f"(fila(s) {rows_txt}) para {it.employee_full_name} ({employee_id}). "
            f"Se crea el vínculo de verificación BULK_IMPORT sin duplicar la interacción.{reclass_txt}"
        )
    return (
        f"Interacción {type_label} declarada como 'SI' en el Excel normalizado '{parsed.file_name}' "
        f"(fila(s) {rows_txt}) para {it.employee_full_name} ({employee_id}). "
        f"Verificación por lote (BULK_IMPORT) respaldada por evidencia adjunta; el Excel no contiene "
        f"texto de comentario ni fecha/hora exacta de la interacción.{reclass_txt}"
    )


async def import_into_database(parsed: ParsedWorkbook, args: argparse.Namespace) -> dict[str, Any]:
    from sqlalchemy import inspect, select, text
    from sqlalchemy.exc import IntegrityError

    from config import settings
    from core.audit.service import record_audit_event
    from core.cache import invalidate_all_caches
    from core.security.encryption import encrypt_field, hash_blind_index
    from database import AsyncSessionLocal, async_engine, utc_now
    from modules.employees.models import Employee
    from modules.interactions.models import Interaction, InteractionEvidence
    from modules.publications.models import Publication
    from modules.publications.service import PublicationService
    from modules.shared.enums import (
        CaptureMethod,
        DataOriginType,
        EmployeeStatus,
        VerificationStatus,
    )
    from modules.social_accounts.models import SocialPlatform
    from modules.verification.models import Verification

    dialect_name = async_engine.dialect.name
    summary = build_parsed_summary(parsed)
    summary["database"] = {
        "dialect": dialect_name,
        "url": mask_database_url(str(async_engine.url)),
    }
    db_report: dict[str, Any] = {
        "status": "PENDING",
        "correlation_id": f"xls-import-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}-{uuid.uuid4().hex[:8]}",
        "platforms": {},
        "employees": {"matched_existing": 0, "created": 0, "details": []},
        "publications": {
            "created": 0,
            "reused_existing": 0,
            "unused_skipped": summary["publications_detected"]["without_interactions_skipped"],
            "created_detail": [],
        },
        "interactions": {
            "created": 0,
            "already_existing_xls": 0,
            "matched_existing_semantic": 0,
            "semantic_verifications_created": 0,
            "existing_xls_verifications_completed": 0,
            "evidences_created": 0,
            "verifications_created": 0,
            "by_platform_type": {},
        },
        "errors": [],
    }

    # 1. Verificar conectividad y esquema
    try:
        async with async_engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
            existing_tables = set(await conn.run_sync(lambda sync_conn: inspect(sync_conn).get_table_names()))
    except Exception as exc:
        raise RuntimeError(
            f"No se pudo conectar a la base de datos ({mask_database_url(str(async_engine.url))}): {exc}"
        ) from exc
    missing_tables = sorted(REQUIRED_TABLES - existing_tables)
    if missing_tables:
        raise RuntimeError(
            "La base de datos no tiene el esquema esperado. Faltan tablas: "
            + ", ".join(missing_tables)
            + ". Ejecute primero: alembic upgrade head"
        )

    correlation_id = db_report["correlation_id"]
    now = utc_now()
    batch_size = max(50, int(args.batch_size or 500))

    async with AsyncSessionLocal() as db:
        try:
            if dialect_name == "postgresql":
                await db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": ADVISORY_LOCK_KEY})

            # 2. Plataformas
            platforms: dict[str, SocialPlatform] = {}
            for plat in (await db.execute(select(SocialPlatform))).scalars().all():
                platforms[plat.name.upper()] = plat
            platform_defaults = {
                "FACEBOOK": ("Facebook / Meta", settings.FACEBOOK_GRAPH_VERSION),
                "TIKTOK": ("TikTok", "v2"),
            }
            for pname, (display, api_ver) in platform_defaults.items():
                if pname not in platforms:
                    new_plat = SocialPlatform(
                        name=pname,
                        display_name=display,
                        is_active=True,
                        api_version=(api_ver or "v26.0")[:20],
                    )
                    db.add(new_plat)
                    await db.flush()
                    platforms[pname] = new_plat
                    db_report["platforms"][pname] = {"id": str(new_plat.id), "created": True}
                else:
                    db_report["platforms"][pname] = {"id": str(platforms[pname].id), "created": False}

            # 3. Publicaciones existentes (ID exacto y forma canónica)
            all_pubs = (await db.execute(select(Publication))).scalars().all()
            pub_by_exact: dict[tuple[uuid.UUID, str], Publication] = {
                (p.platform_id, p.external_post_id): p for p in all_pubs
            }
            pub_by_canonical: dict[tuple[uuid.UUID, str], Publication] = {}
            for p in all_pubs:
                key = (p.platform_id, PublicationService.canonical_post_key(p.external_post_id))
                pub_by_canonical.setdefault(key, p)

            used_pub_keys = {(it.platform, it.external_post_id) for it in parsed.interactions.values()}
            resolved_pubs: dict[tuple[str, str], Publication] = {}
            for key in sorted(used_pub_keys):
                ppub = parsed.publications[key]
                plat = platforms[ppub.platform]
                existing_pub = pub_by_exact.get((plat.id, ppub.external_post_id))
                if existing_pub is None:
                    canon = PublicationService.canonical_post_key(ppub.external_post_id)
                    existing_pub = pub_by_canonical.get((plat.id, canon))
                if existing_pub is not None:
                    if not existing_pub.post_url:
                        existing_pub.post_url = ppub.post_url[:500]
                    resolved_pubs[key] = existing_pub
                    pub_by_exact[(existing_pub.platform_id, existing_pub.external_post_id)] = existing_pub
                    db_report["publications"]["reused_existing"] += 1
                    continue
                new_pub = Publication(
                    platform_id=plat.id,
                    institutional_account_id=None,
                    external_post_id=ppub.external_post_id,
                    post_url=ppub.post_url[:500],
                    published_at=ppub.published_at,
                    content_text=None,
                    media_type=ppub.media_type,
                    is_monitored=True,
                )
                db.add(new_pub)
                resolved_pubs[key] = new_pub
                pub_by_exact[(plat.id, new_pub.external_post_id)] = new_pub
                pub_by_canonical[(plat.id, PublicationService.canonical_post_key(new_pub.external_post_id))] = new_pub
                db_report["publications"]["created"] += 1
                db_report["publications"]["created_detail"].append(
                    {
                        "id": str(new_pub.id),
                        "platform": ppub.platform,
                        "external_post_id": ppub.external_post_id,
                        "post_url": ppub.post_url,
                        "published_at": ppub.published_at.isoformat(),
                        "media_type": ppub.media_type,
                        "source_rows": sorted(ppub.source_rows),
                    }
                )
            await db.flush()

            # 4. Funcionarios: emparejar o crear
            all_employees = (await db.execute(select(Employee))).scalars().all()
            emp_by_exact: dict[str, list[Employee]] = defaultdict(list)
            emp_by_tokens: dict[tuple[str, ...], list[Employee]] = defaultdict(list)
            emp_by_id: dict[str, Employee] = {}
            for emp in all_employees:
                emp_by_id[emp.employee_id] = emp
                full_norm = norm_text(f"{emp.first_name} {emp.last_name}")
                if full_norm:
                    emp_by_exact[full_norm].append(emp)
                    emp_by_tokens[tuple(sorted(full_norm.split()))].append(emp)

            def pick_employee(candidates: list[Employee], excel_name: str) -> Employee:
                uniq = list({e.employee_id: e for e in candidates}.values())
                if len(uniq) == 1:
                    return uniq[0]
                active = [e for e in uniq if (e.status or "").upper() == EmployeeStatus.ACTIVE.value]
                if len(active) == 1:
                    return active[0]
                ids = ", ".join(e.employee_id for e in uniq)
                raise RuntimeError(
                    f"Nombre ambiguo en el padrón para '{excel_name}': coincide con varios "
                    f"funcionarios ({ids}). Resuelva el duplicado antes de importar."
                )

            resolved_employees: dict[str, Employee] = {}
            for emp_norm in sorted(parsed.employees):
                excel_name = parsed.employees[emp_norm]
                emp: Employee | None = None
                candidates = emp_by_exact.get(emp_norm) or emp_by_tokens.get(tuple(sorted(emp_norm.split())))
                if candidates:
                    emp = pick_employee(candidates, excel_name)
                    db_report["employees"]["matched_existing"] += 1
                    match_mode = "MATCHED"
                elif args.create_missing_employees:
                    tokens = excel_name.split()
                    if len(tokens) >= 4:
                        first_name, last_name = " ".join(tokens[:-2]), " ".join(tokens[-2:])
                    elif len(tokens) == 3:
                        first_name, last_name = tokens[0], " ".join(tokens[1:])
                    elif len(tokens) == 2:
                        first_name, last_name = tokens[0], tokens[1]
                    else:
                        first_name, last_name = excel_name, ""
                    first_name, last_name = first_name[:100], last_name[:100]
                    emp_id = ""
                    doc_num = ""
                    for hash_len in (8, 12, 16, 24, 32):
                        name_hash = hashlib.sha256(emp_norm.encode("utf-8")).hexdigest()[:hash_len].upper()
                        cand_id = f"EMP-XLS-{name_hash}"
                        existing_candidate = emp_by_id.get(cand_id)
                        if existing_candidate is None:
                            emp_id, doc_num = cand_id, f"AUTO-XLS-{name_hash}"
                            break
                        cand_norm = norm_text(
                            f"{existing_candidate.first_name} {existing_candidate.last_name}"
                        )
                        if cand_norm == emp_norm:
                            emp = existing_candidate
                            break
                    if emp is None:
                        if not emp_id:
                            raise RuntimeError(
                                f"No se pudo generar un employee_id único para '{excel_name}'."
                            )
                        emp = Employee(
                            employee_id=emp_id,
                            document_number_encrypted=encrypt_field(doc_num),
                            document_hash=hash_blind_index(doc_num),
                            first_name=first_name,
                            last_name=last_name,
                            organizational_unit_id=None,
                            direction_name=None,
                            position_id=None,
                            created_by_user_id=None,
                            status=EmployeeStatus.ACTIVE.value,
                        )
                        db.add(emp)
                        await db.flush()
                        emp_by_id[emp.employee_id] = emp
                        emp_by_exact[emp_norm].append(emp)
                        emp_by_tokens[tuple(sorted(emp_norm.split()))].append(emp)
                        db_report["employees"]["created"] += 1
                        match_mode = "CREATED"
                    else:
                        db_report["employees"]["matched_existing"] += 1
                        match_mode = "MATCHED"
                else:
                    raise RuntimeError(
                        f"El funcionario '{excel_name}' no existe en el padrón y se deshabilitó "
                        "la creación automática (--no-create-missing-employees)."
                    )
                resolved_employees[emp_norm] = emp
                db_report["employees"]["details"].append(
                    {
                        "excel_name": excel_name,
                        "normalized_name": emp_norm,
                        "employee_id": emp.employee_id,
                        "status": match_mode,
                        "rows": parsed.employee_row_counts[emp_norm],
                    }
                )

            # 5. Interacciones existentes con prefijo xls_ (idempotencia de re-ejecución)
            existing_xls_rows = (
                await db.execute(
                    select(Interaction.id, Interaction.platform_id, Interaction.external_interaction_id)
                    .where(Interaction.external_interaction_id.startswith("xls_", autoescape=True))
                )
            ).all()
            existing_xls_map: dict[tuple[uuid.UUID, str], uuid.UUID] = {
                (row.platform_id, row.external_interaction_id): row.id for row in existing_xls_rows
            }
            verified_xls_ext_ids: set[str] = set()
            if existing_xls_rows:
                verif_rows = (
                    await db.execute(
                        select(Interaction.external_interaction_id, Verification.employee_id)
                        .join(Verification, Verification.interaction_id == Interaction.id)
                        .where(Interaction.external_interaction_id.startswith("xls_", autoescape=True))
                    )
                ).all()
                verified_xls_ext_ids = {row.external_interaction_id for row in verif_rows}

            # 6. Interacciones ya capturadas por Meta/sync u otro origen (evitar doble conteo)
            used_pub_ids = [pub.id for pub in resolved_pubs.values()]
            semantic_by_author: dict[tuple[uuid.UUID, str, str], uuid.UUID] = {}
            semantic_by_name: dict[tuple[uuid.UUID, str, str], uuid.UUID] = {}
            existing_semantic_ids: set[uuid.UUID] = set()
            for start in range(0, len(used_pub_ids), 400):
                chunk = used_pub_ids[start:start + 400]
                rows = (
                    await db.execute(
                        select(
                            Interaction.id,
                            Interaction.publication_id,
                            Interaction.interaction_type,
                            Interaction.external_author_id,
                            Interaction.external_author_name,
                        ).where(Interaction.publication_id.in_(chunk))
                    )
                ).all()
                for row in rows:
                    itype = (row.interaction_type or "").upper().strip()
                    if not row.publication_id or not itype:
                        continue
                    auth_id = (row.external_author_id or "").strip().lower()
                    if auth_id:
                        semantic_by_author.setdefault((row.publication_id, itype, auth_id), row.id)
                    auth_name = norm_text(row.external_author_name or "")
                    if auth_name:
                        semantic_by_name.setdefault((row.publication_id, itype, auth_name), row.id)
                        # También tolerar nombres en orden distinto
                        tok_key = " ".join(sorted(auth_name.split()))
                        if tok_key:
                            semantic_by_name.setdefault((row.publication_id, itype, f"~{tok_key}"), row.id)

            # Verificaciones ya existentes para interacciones semánticas que podríamos enlazar
            semantic_verif_pairs: set[tuple[uuid.UUID, str]] = set()
            semantic_verif_checked: set[uuid.UUID] = set()

            async def ensure_semantic_verif_pairs(ids: set[uuid.UUID]) -> None:
                pending = [iid for iid in ids if iid not in semantic_verif_checked]
                for start in range(0, len(pending), 400):
                    chunk = pending[start:start + 400]
                    vrows = (
                        await db.execute(
                            select(Verification.interaction_id, Verification.employee_id).where(
                                Verification.interaction_id.in_(chunk)
                            )
                        )
                    ).all()
                    for vrow in vrows:
                        if vrow.employee_id:
                            semantic_verif_pairs.add((vrow.interaction_id, vrow.employee_id.strip()))
                semantic_verif_checked.update(pending)

            # 7. Clasificar cada interacción deseada y crear las nuevas en lotes
            new_interactions = 0
            evidence_created = 0
            verification_created = 0
            created_by_pt: dict[str, Counter[str]] = defaultdict(Counter)
            pending_semantic: list[tuple[ParsedInteraction, uuid.UUID, str, str, str]] = []
            pending_buffer: list[Any] = []

            for it in parsed.interactions.values():
                plat = platforms[it.platform]
                ppub = parsed.publications[(it.platform, it.external_post_id)]
                pub = resolved_pubs[(it.platform, it.external_post_id)]
                emp = resolved_employees[it.employee_norm]

                existing_xls_id = existing_xls_map.get((plat.id, it.external_interaction_id))
                if existing_xls_id is not None:
                    db_report["interactions"]["already_existing_xls"] += 1
                    if it.external_interaction_id not in verified_xls_ext_ids:
                        # Reparación defensiva: interacción xls existente sin verificación
                        verif = Verification(
                            id=uuid.uuid4(),
                            interaction_id=existing_xls_id,
                            employee_id=emp.employee_id,
                            verification_status=VerificationStatus.CONFIRMED.value,
                            verification_method="BULK_IMPORT",
                            verified_at=now,
                            verified_by_user_id=IMPORT_USER_ID,
                            explanation=_verification_explanation(parsed, it, emp.employee_id, mode="existing_xls"),
                        )
                        db.add(verif)
                        pending_buffer.append(verif)
                        db_report["interactions"]["existing_xls_verifications_completed"] += 1
                    continue

                # ¿Existe ya la misma interacción (funcionario+publicación+tipo) por otra vía?
                sem_id = semantic_by_author.get((pub.id, it.interaction_type, emp.employee_id.strip().lower()))
                if sem_id is None:
                    sem_id = semantic_by_name.get((pub.id, it.interaction_type, it.employee_norm))
                if sem_id is None:
                    tok_key = " ".join(sorted(it.employee_norm.split()))
                    sem_id = semantic_by_name.get((pub.id, it.interaction_type, f"~{tok_key}"))
                if sem_id is not None:
                    db_report["interactions"]["matched_existing_semantic"] += 1
                    existing_semantic_ids.add(sem_id)
                    pending_semantic.append(
                        (
                            it,
                            sem_id,
                            emp.employee_id,
                            _verification_explanation(
                                parsed, it, emp.employee_id, mode="semantic_existing",
                                existing_interaction_id=str(sem_id),
                            ),
                            "semantic_existing",
                        )
                    )
                    continue

                evidence_content, evidence_hash = _build_evidence_payload(parsed, it, ppub, emp.employee_id)
                interaction_id = uuid.uuid4()
                evidence_id = uuid.uuid4()
                verification_id = uuid.uuid4()

                interaction = Interaction(
                    id=interaction_id,
                    publication_id=pub.id,
                    platform_id=plat.id,
                    interaction_type=it.interaction_type,
                    external_interaction_id=it.external_interaction_id,
                    external_post_id=it.external_post_id,
                    external_author_id=emp.employee_id,
                    external_author_name=it.employee_full_name,
                    content_text=None,
                    reaction_type=it.reaction_type,
                    external_created_at=None,
                    captured_at=now,
                    capture_method=CaptureMethod.MANUAL_IMPORT.value,
                    api_version=None,
                    data_origin_type=DataOriginType.EMPLOYEE_INTERACTION_OFFICIAL.value,
                    source_platform=it.platform,
                    source_account_id=None,
                    raw_payload_ref=evidence_hash,
                    correlation_id=correlation_id,
                )
                evidence = InteractionEvidence(
                    id=evidence_id,
                    interaction_id=interaction_id,
                    evidence_type="MANUAL_NOTE",
                    content=evidence_content,
                    content_hash=evidence_hash,
                    created_at=now,
                    created_by_user_id=IMPORT_USER_ID,
                )
                verification = Verification(
                    id=verification_id,
                    interaction_id=interaction_id,
                    employee_id=emp.employee_id,
                    verification_status=VerificationStatus.CONFIRMED.value,
                    verification_method="BULK_IMPORT",
                    verified_at=now,
                    verified_by_user_id=IMPORT_USER_ID,
                    explanation=_verification_explanation(parsed, it, emp.employee_id, mode="new"),
                    evidence_id=evidence_id,
                )
                db.add_all([interaction, evidence, verification])
                pending_buffer.extend([interaction, evidence, verification])
                new_interactions += 1
                evidence_created += 1
                verification_created += 1
                created_by_pt[it.platform][it.interaction_type] += 1
                if len(pending_buffer) >= batch_size * 3:
                    await db.flush()
                    pending_buffer.clear()

            await db.flush()
            pending_buffer.clear()

            # 8. Verificaciones para interacciones semánticas existentes (si faltan)
            if pending_semantic:
                await ensure_semantic_verif_pairs({sem_id for _, sem_id, _, _, _ in pending_semantic})
                for it, sem_id, emp_id, explanation, _mode in pending_semantic:
                    if (sem_id, emp_id.strip()) in semantic_verif_pairs:
                        continue
                    verif = Verification(
                        id=uuid.uuid4(),
                        interaction_id=sem_id,
                        employee_id=emp_id,
                        verification_status=VerificationStatus.CONFIRMED.value,
                        verification_method="BULK_IMPORT",
                        verified_at=now,
                        verified_by_user_id=IMPORT_USER_ID,
                        explanation=explanation,
                    )
                    db.add(verif)
                    semantic_verif_pairs.add((sem_id, emp_id.strip()))
                    db_report["interactions"]["semantic_verifications_created"] += 1
                    if len(pending_buffer) >= batch_size:
                        await db.flush()
                        pending_buffer.clear()
                    pending_buffer.append(verif)
                await db.flush()
                pending_buffer.clear()

            db_report["interactions"]["created"] = new_interactions
            db_report["interactions"]["evidences_created"] = evidence_created
            db_report["interactions"]["verifications_created"] = verification_created
            db_report["interactions"]["by_platform_type"] = {
                plat: {t: created_by_pt[plat].get(t, 0) for t in VALID_INTERACTION_TYPES}
                for plat in sorted(created_by_pt)
            }

            # 9. Evento de auditoría y commit único (atomicidad total)
            audit_details = {
                "operation": "EXCEL_INTERACTIONS_BULK_IMPORT",
                "file_name": parsed.file_name,
                "file_sha256": parsed.file_sha256,
                "sheet": parsed.sheet,
                "total_data_rows": parsed.total_rows,
                "excel_summary": {
                    "interactions_unique": len(parsed.interactions),
                    "publications_with_interactions": len(used_pub_keys),
                    "employees_in_excel": len(parsed.employees),
                },
                "db_changes": {
                    "employees_created": db_report["employees"]["created"],
                    "employees_matched_existing": db_report["employees"]["matched_existing"],
                    "publications_created": db_report["publications"]["created"],
                    "publications_reused_existing": db_report["publications"]["reused_existing"],
                    "interactions_created": db_report["interactions"]["created"],
                    "interactions_already_existing_xls": db_report["interactions"]["already_existing_xls"],
                    "interactions_matched_existing_semantic": db_report["interactions"]["matched_existing_semantic"],
                    "evidences_created": db_report["interactions"]["evidences_created"],
                    "verifications_created": db_report["interactions"]["verifications_created"],
                    "semantic_verifications_created": db_report["interactions"]["semantic_verifications_created"],
                },
                "anomalies": {
                    "base_url_rows_count": parsed.anomalies.get("base_url_rows_count", 0),
                    "base_url_skipped_interactions": parsed.anomalies.get("base_url_skipped_interactions", 0),
                    "reclassified_rows_count": parsed.anomalies.get("reclassified_rows_count", 0),
                    "reclassified_interactions": parsed.anomalies.get("reclassified_interactions", 0),
                    "duplicate_occurrences_removed": parsed.anomalies.get("duplicate_occurrences_removed", 0),
                    "tt_url_without_tt_flags_count": parsed.anomalies.get("tt_url_without_tt_flags_count", 0),
                    "cross_date_duplicate_groups": parsed.anomalies.get("cross_date_duplicate_groups", 0),
                },
            }
            await record_audit_event(
                db,
                action="EXECUTE",
                entity_name="InteractionImportBatch",
                entity_id=parsed.file_sha256[:16],
                user_id=IMPORT_USER_ID,
                user_email=None,
                previous_state=None,
                new_state={"status": "COMPLETED", "correlation_id": correlation_id},
                details=audit_details,
                correlation_id=correlation_id,
            )
            await db.commit()
            db_report["status"] = "COMPLETED"
        except IntegrityError as exc:
            await db.rollback()
            db_report["status"] = "FAILED"
            db_report["errors"].append(f"IntegrityError (rollback total): {exc.orig}")
            raise
        except Exception as exc:
            await db.rollback()
            db_report["status"] = "FAILED"
            db_report["errors"].append(str(exc))
            raise

    try:
        invalidate_all_caches()
    except Exception:
        pass

    summary["database"].update(db_report)
    return summary


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _print_db_report(report: dict[str, Any]) -> None:
    db_rep = report.get("database", {})
    print("=" * 78)
    print("RESULTADO DE LA IMPORTACIÓN A BASE DE DATOS")
    print("=" * 78)
    print(f"Estado          : {db_rep.get('status')}")
    print(f"Motor / URL     : {db_rep.get('dialect')}  {db_rep.get('url')}")
    print(f"Correlación     : {db_rep.get('correlation_id')}")
    emp = db_rep.get("employees", {})
    print(f"Funcionarios    : {emp.get('matched_existing', 0)} emparejados, {emp.get('created', 0)} creados")
    for item in emp.get("details", []):
        if item.get("status") == "CREATED":
            print(f"    + CREADO {item['employee_id']}: {item['excel_name']} ({item['rows']} filas)")
    pubs = db_rep.get("publications", {})
    print(f"Publicaciones   : {pubs.get('created', 0)} creadas, {pubs.get('reused_existing', 0)} reutilizadas existentes,"
          f" {pubs.get('unused_skipped', 0)} omitidas sin interacciones")
    inter = db_rep.get("interactions", {})
    print(f"Interacciones   : {inter.get('created', 0)} creadas nuevas")
    print(f"    - ya existentes (xls_): {inter.get('already_existing_xls', 0)}")
    print(f"    - coincidencias semánticas con datos previos (sin duplicar): {inter.get('matched_existing_semantic', 0)}")
    print(f"Evidencias      : {inter.get('evidences_created', 0)} creadas")
    print(f"Verificaciones  : {inter.get('verifications_created', 0)} creadas para nuevas;"
          f" {inter.get('semantic_verifications_created', 0)} para existentes;"
          f" {inter.get('existing_xls_verifications_completed', 0)} completadas")
    for plat, counts in inter.get("by_platform_type", {}).items():
        print(f"    - {plat} creadas: LIKE={counts.get('LIKE', 0)} COMMENT={counts.get('COMMENT', 0)} SHARE={counts.get('SHARE', 0)}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Importa reacciones, comentarios y compartidos del Excel normalizado a GAMEA Social Monitor."
    )
    parser.add_argument("--excel", required=True, help="Ruta al archivo .xlsx normalizado")
    parser.add_argument("--sheet", default="Datos_Normalizados", help="Nombre de la hoja (default: Datos_Normalizados)")
    parser.add_argument("--database-url", default=None, help="URL de BD (por defecto usa DATABASE_URL del .env)")
    parser.add_argument("--dry-run", action="store_true", help="Sólo lee y analiza el Excel; no escribe en BD")
    parser.add_argument(
        "--no-create-missing-employees",
        dest="create_missing_employees",
        action="store_false",
        default=True,
        help="No crear funcionarios ausentes del padrón (aborta si falta alguno)",
    )
    parser.add_argument("--batch-size", type=int, default=500, help="Tamaño de lote para flush a BD (default 500)")
    parser.add_argument("--report-json", default=None, help="Ruta opcional para guardar el reporte completo en JSON")
    args = parser.parse_args(argv)

    excel_path = Path(args.excel).expanduser()
    if not excel_path.is_file():
        print(f"ERROR: no existe el archivo Excel: {excel_path}", file=sys.stderr)
        return 1

    try:
        parsed = parse_workbook(excel_path, args.sheet)
    except Exception as exc:
        print(f"ERROR al leer el Excel: {exc}", file=sys.stderr)
        return 1

    summary = build_parsed_summary(parsed)
    _print_parsed_summary(summary)

    if args.dry_run:
        print("=" * 78)
        print("MODO DRY-RUN: no se realizó ninguna escritura en la base de datos.")
        if args.report_json:
            Path(args.report_json).write_text(
                json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            print(f"Reporte JSON guardado en: {args.report_json}")
        return 0

    try:
        async_url = configure_backend_environment(args.database_url)
        print(f"Base de datos objetivo: {mask_database_url(str(async_url))}")
        full_report = asyncio.run(import_into_database(parsed, args))
    except Exception as exc:
        print(f"ERROR durante la importación (se revirtió la transacción): {exc}", file=sys.stderr)
        return 2

    _print_db_report(full_report)
    if args.report_json:
        Path(args.report_json).write_text(
            json.dumps(full_report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"Reporte JSON guardado en: {args.report_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
