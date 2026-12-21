"""
Script de Migración Segura para Producción
GAMEA Social Monitor

Este script realiza la importación de datos desde el archivo Excel
DAtos_Normalizados_Img_Coorporativa.xlsx hacia tablas paralelas (aisladas)
en la base de datos de producción de PostgreSQL.

Garantías de Seguridad:
1. No elimina ni modifica tablas existentes (social_accounts, publications, interactions)
2. Utiliza tablas dedicadas (excel_import_*) para evitar cualquier conflicto
3. Transaccionalidad total (rollback automático en caso de error)
4. Trazabilidad completa con logs y reportes
"""

import sys
import os
import hashlib
import json
import uuid
from datetime import datetime
from typing import Dict, List, Any

# Agregar el directorio actual al path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
# Agregar site-packages del venv del proyecto
_venv_site_packages = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.venv', 'Lib', 'site-packages')
if os.path.isdir(_venv_site_packages) and _venv_site_packages not in sys.path:
    sys.path.insert(0, _venv_site_packages)

# Importar dependencias de SQLAlchemy y Pandas
import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

# Configuración de base de datos de producción desde el entorno
from backend.config import settings

def calculate_file_hash(file_path: str) -> str:
    """Calcula el hash SHA-256 de un archivo para verificar integridad."""
    sha256_hash = hashlib.sha256()
    with open(file_path, "rb") as f:
        for byte_block in iter(lambda: f.read(4096), b""):
            sha256_hash.update(byte_block)
    return sha256_hash.hexdigest()

def run_safe_migration():
    """Ejecuta la migración segura hacia tablas paralelas en producción."""
    excel_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "DAtos_Normalizados_Img_Coorporativa.xlsx")

    print("=" * 70)
    print(" 🚀 INICIANDO MIGRACIÓN SEGURA PARA PRODUCCIÓN - GAMEA SOCIAL MONITOR")
    print("=" * 70)

    if not os.path.exists(excel_path):
        print(f"❌ Error: No se encuentra el archivo Excel en {excel_path}")
        return False

    # 1. Calcular hash del archivo
    file_hash = calculate_file_hash(excel_path)
    print(f"📁 Archivo Excel encontrado: {os.path.basename(excel_path)}")
    print(f"🔐 Hash SHA-256: {file_hash[:16]}...")

    # 2. Conectar a PostgreSQL usando la configuración del sistema
    db_url = settings.DATABASE_URL
    # Asegurar que use psycopg2 para SQLAlchemy sincrónico
    if db_url.startswith("postgresql+asyncpg://"):
        db_url = db_url.replace("postgresql+asyncpg://", "postgresql+psycopg2://")
    elif db_url.startswith("postgresql://"):
        db_url = db_url.replace("postgresql://", "postgresql+psycopg2://")

    print(f"🗄️ Conectando a PostgreSQL...")

    try:
        engine = create_engine(db_url)
        SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        print("✓ Conexión a PostgreSQL establecida correctamente")
    except Exception as e:
        print(f"❌ Error de conexión a PostgreSQL: {str(e)}")
        print("💡 Sugerencia: Verifique que la base de datos esté accesible y las credenciales sean correctas.")
        return False

    # 3. Leer y procesar datos del Excel
    print("📊 Leyendo datos del archivo Excel...")
    try:
        df = pd.read_excel(excel_path, sheet_name=0)
        total_rows = len(df)
        print(f"✓ Se leyeron {total_rows} registros del archivo Excel")
    except Exception as e:
        print(f"❌ Error al leer el archivo Excel: {str(e)}")
        return False

    # 4. Crear tablas de importación segura si no existen
    print("🛠️ Creando tablas de importación segura (aisladas de producción)...")
    create_tables_sql = """
    -- Tabla de Trabajos de Importación
    CREATE TABLE IF NOT EXISTS excel_import_jobs (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        filename VARCHAR(500) NOT NULL,
        file_hash VARCHAR(64) NOT NULL,
        total_rows INTEGER NOT NULL,
        processed_rows INTEGER DEFAULT 0,
        failed_rows INTEGER DEFAULT 0,
        status VARCHAR(50) DEFAULT 'PENDING',
        started_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
        completed_at TIMESTAMP WITH TIME ZONE,
        error_summary TEXT
    );

    -- Tabla de Registros de Importación
    CREATE TABLE IF NOT EXISTS excel_import_records (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        import_job_id UUID NOT NULL REFERENCES excel_import_jobs(id) ON DELETE CASCADE,
        original_row_number INTEGER NOT NULL,
        employee_full_name VARCHAR(500) NOT NULL,
        publication_date TIMESTAMP WITH TIME ZONE,
        facebook_post_url TEXT,
        tiktok_post_url TEXT,
        facebook_like BOOLEAN,
        facebook_comment BOOLEAN,
        facebook_share BOOLEAN,
        facebook_total INTEGER DEFAULT 0,
        tiktok_like BOOLEAN,
        tiktok_comment BOOLEAN,
        tiktok_share BOOLEAN,
        tiktok_total INTEGER DEFAULT 0,
        month_period VARCHAR(100),
        is_processed BOOLEAN DEFAULT FALSE,
        error_message TEXT,
        source_file_record_id INTEGER,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
    );

    -- Tabla de Publicaciones Importadas
    CREATE TABLE IF NOT EXISTS excel_import_publications (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        excel_import_record_id UUID NOT NULL REFERENCES excel_import_records(id) ON DELETE CASCADE,
        platform VARCHAR(50) NOT NULL,
        external_post_id VARCHAR(100) NOT NULL,
        post_url TEXT NOT NULL,
        total_engagement INTEGER DEFAULT 0,
        captured_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
    );

    -- Tabla de Interacciones Importadas
    CREATE TABLE IF NOT EXISTS excel_import_interactions (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        publication_id UUID NOT NULL REFERENCES excel_import_publications(id) ON DELETE CASCADE,
        interaction_type VARCHAR(50) NOT NULL,
        platform VARCHAR(50) NOT NULL,
        is_positive BOOLEAN,
        captured_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
    );

    -- Tabla de Resumen
    CREATE TABLE IF NOT EXISTS excel_migration_summaries (
        id SERIAL PRIMARY KEY,
        import_job_id UUID NOT NULL REFERENCES excel_import_jobs(id) ON DELETE CASCADE,
        unique_employees INTEGER DEFAULT 0,
        total_facebook_publications INTEGER DEFAULT 0,
        total_tiktok_publications INTEGER DEFAULT 0,
        total_interactions_imported INTEGER DEFAULT 0,
        fb_positive_interactions INTEGER DEFAULT 0,
        tt_positive_interactions INTEGER DEFAULT 0,
        generated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
    );
    """

    try:
        with engine.begin() as conn:
            for statement in create_tables_sql.split(";"):
                if statement.strip():
                    conn.execute(text(statement))
        print("✓ Tablas de importación segura creadas/verificadas exitosamente")
    except Exception as e:
        print(f"❌ Error al crear tablas de importación: {str(e)}")
        return False

    # 5. Ejecutar importación transaccional
    job_id = str(uuid.uuid4())
    print(f"🔄 Iniciando trabajo de importación (ID: {job_id})")

    processed_count = 0
    failed_count = 0
    errors_list = []

    try:
        with engine.begin() as conn:
            # Registrar inicio del trabajo
            conn.execute(
                text("""
                    INSERT INTO excel_import_jobs (id, filename, file_hash, total_rows, status, started_at)
                    VALUES (:id, :filename, :file_hash, :total_rows, 'IN_PROGRESS', NOW())
                """),
                {
                    "id": job_id,
                    "filename": os.path.basename(excel_path),
                    "file_hash": file_hash,
                    "total_rows": total_rows
                }
            )

            # Procesar filas
            print("⏳ Procesando registros (esto puede tomar unos segundos)...")

            for index, row in df.iterrows():
                try:
                    # Mapear datos de la fila con manejo seguro de codificación
                    row_num = int(row.get('  n', index + 1))
                    full_name = str(row.get('Nombre Completo', ''))

                    # Fecha de publicación
                    pub_date = row.get('Fecha de Publicacin')
                    if pd.isna(pub_date):
                        pub_date = row.get('Fecha de Publicación')

                    if pd.notna(pub_date):
                        pub_date = pd.to_datetime(pub_date).isoformat()
                    else:
                        pub_date = None

                    fb_url = str(row.get('Post Facebook', '')) if pd.notna(row.get('Post Facebook')) else None
                    tt_url = str(row.get('Post TikTok', '')) if pd.notna(row.get('Post TikTok')) else None

                    # Booleanos de Facebook (SI = True, vacío = None)
                    fb_like = True if str(row.get('FB Like', '')).strip().upper() == 'SI' else None
                    fb_comentar = True if str(row.get('FB Comentar', '')).strip().upper() == 'SI' else None
                    fb_compartir = True if str(row.get('FB Compartir', '')).strip().upper() == 'SI' else None
                    fb_total = int(row.get('Total FB', 0)) if pd.notna(row.get('Total FB')) else 0

                    # Booleanos de TikTok
                    tt_like_val = str(row.get('TT Like', '')).strip().upper()
                    tt_like = True if tt_like_val == 'SI' else (False if tt_like_val == 'NO' else None)

                    tt_com_val = str(row.get('TT Comentar', '')).strip().upper()
                    tt_comentar = True if tt_com_val == 'SI' else (False if tt_com_val == 'NO' else None)

                    tt_share_val = str(row.get('TT Compartir', '')).strip().upper()
                    tt_compartir = True if tt_share_val == 'SI' else (False if tt_share_val == 'NO' else None)

                    tt_total = int(row.get('Total TT', 0)) if pd.notna(row.get('Total TT')) else 0

                    month_period = str(row.get('Mes', '')) if pd.notna(row.get('Mes')) else 'Desconocido'

                    # Insertar registro de importación
                    record_id = str(uuid.uuid4())
                    conn.execute(
                        text("""
                            INSERT INTO excel_import_records (
                                id, import_job_id, original_row_number, employee_full_name,
                                publication_date, facebook_post_url, tiktok_post_url,
                                facebook_like, facebook_comment, facebook_share, facebook_total,
                                tiktok_like, tiktok_comment, tiktok_share, tiktok_total,
                                month_period, is_processed, source_file_record_id
                            ) VALUES (
                                :id, :job_id, :row_num, :full_name,
                                :pub_date, :fb_url, :tt_url,
                                :fb_like, :fb_comentar, :fb_compartir, :fb_total,
                                :tt_like, :tt_comentar, :tt_compartir, :tt_total,
                                :month_period, TRUE, :row_num
                            )
                        """),
                        {
                            "id": record_id,
                            "job_id": job_id,
                            "row_num": row_num,
                            "full_name": full_name,
                            "pub_date": pub_date,
                            "fb_url": fb_url,
                            "tt_url": tt_url,
                            "fb_like": fb_like,
                            "fb_comentar": fb_comentar,
                            "fb_compartir": fb_compartir,
                            "fb_total": fb_total,
                            "tt_like": tt_like,
                            "tt_comentar": tt_comentar,
                            "tt_compartir": tt_compartir,
                            "tt_total": tt_total,
                            "month_period": month_period
                        }
                    )

                    # Si hay URL de Facebook, crear publicación e interacciones asociadas
                    if fb_url and fb_url != 'nan':
                        pub_id = str(uuid.uuid4())
                        ext_post_id = f"FB_{hashlib.md5(fb_url.encode()).hexdigest()[:10]}_{index}"

                        conn.execute(
                            text("""
                                INSERT INTO excel_import_publications (
                                    id, excel_import_record_id, platform, external_post_id, post_url, total_engagement
                                ) VALUES (:id, :record_id, 'FACEBOOK', :ext_id, :url, :engagement)
                            """),
                            {
                                "id": pub_id,
                                "record_id": record_id,
                                "ext_id": ext_post_id,
                                "url": fb_url,
                                "engagement": fb_total
                            }
                        )

                        # Insertar interacciones de Facebook
                        for int_type, int_val in [('LIKE', fb_like), ('COMMENT', fb_comentar), ('SHARE', fb_compartir)]:
                            if int_val is not None:
                                conn.execute(
                                    text("""
                                        INSERT INTO excel_import_interactions (
                                            publication_id, interaction_type, platform, is_positive
                                        ) VALUES (:pub_id, :int_type, 'FACEBOOK', :is_pos)
                                    """),
                                    {
                                        "pub_id": pub_id,
                                        "int_type": int_type,
                                        "is_pos": int_val
                                    }
                                )

                    # Si hay URL de TikTok, crear publicación e interacciones asociadas
                    if tt_url and tt_url != 'nan' and tt_url.strip():
                        pub_id = str(uuid.uuid4())
                        ext_post_id = f"TT_{hashlib.md5(tt_url.encode()).hexdigest()[:10]}_{index}"

                        conn.execute(
                            text("""
                                INSERT INTO excel_import_publications (
                                    id, excel_import_record_id, platform, external_post_id, post_url, total_engagement
                                ) VALUES (:id, :record_id, 'TIKTOK', :ext_id, :url, :engagement)
                            """),
                            {
                                "id": pub_id,
                                "record_id": record_id,
                                "ext_id": ext_post_id,
                                "url": tt_url,
                                "engagement": tt_total
                            }
                        )

                        # Insertar interacciones de TikTok
                        for int_type, int_val in [('LIKE', tt_like), ('COMMENT', tt_comentar), ('SHARE', tt_compartir)]:
                            if int_val is not None:
                                conn.execute(
                                    text("""
                                        INSERT INTO excel_import_interactions (
                                            publication_id, interaction_type, platform, is_positive
                                        ) VALUES (:pub_id, :int_type, 'TIKTOK', :is_pos)
                                    """),
                                    {
                                        "pub_id": pub_id,
                                        "int_type": int_type,
                                        "is_pos": int_val
                                    }
                                )

                    processed_count += 1

                except Exception as row_err:
                    failed_count += 1
                    errors_list.append(f"Fila {index}: {str(row_err)}")

            # Calcular estadísticas y resumen
            unique_emp_count = df['Nombre Completo'].nunique()
            fb_pubs_count = df['Post Facebook'].notna().sum()
            tt_pubs_count = df['Post TikTok'].notna().sum()

            # Contar interacciones positivas importadas
            fb_pos_count = (df['FB Like'] == 'SI').sum() + (df['FB Comentar'] == 'SI').sum() + (df['FB Compartir'] == 'SI').sum()
            tt_pos_count = (df['TT Like'] == 'SI').sum() + (df['TT Comentar'] == 'SI').sum() + (df['TT Compartir'] == 'SI').sum()
            total_int_count = int(fb_pos_count + tt_pos_count)

            # Guardar resumen
            conn.execute(
                text("""
                    INSERT INTO excel_migration_summaries (
                        import_job_id, unique_employees, total_facebook_publications,
                        total_tiktok_publications, total_interactions_imported,
                        fb_positive_interactions, tt_positive_interactions
                    ) VALUES (
                        :job_id, :unique_emp, :fb_pubs, :tt_pubs, :total_int, :fb_pos, :tt_pos
                    )
                """),
                {
                    "job_id": job_id,
                    "unique_emp": unique_emp_count,
                    "fb_pubs": int(fb_pubs_count),
                    "tt_pubs": int(tt_pubs_count),
                    "total_int": total_int_count,
                    "fb_pos": int(fb_pos_count),
                    "tt_pos": int(tt_pos_count)
                }
            )

            # Actualizar estado del trabajo
            error_summary_text = json.dumps(errors_list[:10]) if errors_list else None
            conn.execute(
                text("""
                    UPDATE excel_import_jobs
                    SET status = 'COMPLETED',
                        processed_rows = :processed,
                        failed_rows = :failed,
                        completed_at = NOW(),
                        error_summary = :error_summary
                    WHERE id = :job_id
                """),
                {
                    "job_id": job_id,
                    "processed": processed_count,
                    "failed": failed_count,
                    "error_summary": error_summary_text
                }
            )

        print("\n" + "=" * 70)
        print(" 🎉 MIGRACIÓN SEGURA COMPLETADA EXITOSAMENTE")
        print("=" * 70)
        print(f"📊 Resumen de importación:")
        print(f"  - Registros procesados: {processed_count} / {total_rows}")
        print(f"  - Funcionarios únicos: {df['Nombre Completo'].nunique()}")
        print(f"  - Publicaciones Facebook: {df['Post Facebook'].notna().sum()}")
        print(f"  - Publicaciones TikTok: {df['Post TikTok'].notna().sum()}")
        print(f"  - Errores encontrados: {failed_count}")
        print(f"  - Estado en producción: INTACTO (Tablas paralelas creadas)")
        print("=" * 70)

        return True

    except Exception as e:
        print(f"\n❌ Error crítico durante la migración: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = run_safe_migration()
    sys.exit(0 if success else 1)
