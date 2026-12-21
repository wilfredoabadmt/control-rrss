"""
Excel to PostgreSQL Migration Script

This script migrates data from DAtos_Normalizados_Img_Coorporativa.xlsx
to the PostgreSQL database in the GAMEA Social Monitor system.

The migration follows these phases:
1. Data Extraction - Read and validate Excel data
2. Transformation - Map Excel schema to PostgreSQL schema
3. Loading - Bulk insert into PostgreSQL with proper indexing
"""

import sys
import os
import json
import uuid
from datetime import datetime
from typing import Dict, List, Tuple, Any
from contextlib import contextmanager

# Add site-packages to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '.venv', 'Lib', 'site-packages'))

import pandas as pd
import psycopg2
from psycopg2 import sql
from psycopg2.extras import execute_batch
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

class SocialMediaDataMigrator:
    """Main migration class for social media data from Excel to PostgreSQL."""

    def __init__(self, db_config: Dict[str, str]):
        """Initialize migrator with database configuration."""
        self.db_config = db_config
        self.engine = None
        self.connection = None
        self.migration_id = str(uuid.uuid4())

        # Track migration stats
        self.stats = {
            'accounts_created': 0,
            'publications_created': 0,
            'interactions_created': 0,
            'errors': []
        }

    def connect_to_database(self):
        """Establish database connection."""
        try:
            # Create SQLAlchemy engine
            connection_string = (
                f"postgresql://{self.db_config['user']}:{self.db_config['password']}@"
                f"{self.db_config['host']}:{self.db_config['port']}/"
                f"{self.db_config['database']}"
            )

            self.engine = create_engine(connection_string)
            self.connection = self.engine.connect()

            # Log connection
            self._log_migration("DATABASE_CONNECTION", {
                'status': 'connected',
                'database': self.db_config['database']
            })

            print("✓ Connected to PostgreSQL database")

        except Exception as e:
            error_msg = f"Failed to connect to database: {str(e)}"
            self.stats['errors'].append(error_msg)
            raise Exception(error_msg)

    def disconnect_from_database(self):
        """Close database connection."""
        try:
            if self.connection:
                self.connection.close()
            if self.engine:
                self.engine.dispose()

            self._log_migration("DATABASE_DISCONNECTION", {'status': 'disconnected'})
            print("✓ Disconnected from database")

        except Exception as e:
            print(f"⚠ Warning: Error during disconnection: {str(e)}")

    def extract_excel_data(self, excel_path: str) -> pd.DataFrame:
        """Extract and validate Excel data."""
        try:
            print(f"📊 Extracting data from {excel_path}")

            # Read Excel file
            df = pd.read_excel(excel_path, sheet_name=0)

            # Log extraction
            self._log_migration("DATA_EXTRACTION", {
                'records_count': len(df),
                'columns': list(df.columns),
                'file_path': excel_path
            })

            # Validate data
            validation_results = self._validate_excel_data(df)

            print(f"✓ Extracted {len(df)} records")
            return df, validation_results

        except Exception as e:
            error_msg = f"Failed to extract Excel data: {str(e)}"
            self.stats['errors'].append(error_msg)
            raise Exception(error_msg)

    def _validate_excel_data(self, df: pd.DataFrame) -> Dict[str, Any]:
        """Validate extracted Excel data."""
        validation = {
            'total_rows': len(df),
            'unique_names': df['Nombre Completo'].nunique(),
            'date_coverage': df['Mes'].unique().tolist(),
            'platform_distribution': {
                'facebook': df['Post Facebook'].notna().sum(),
                'tiktok': df['Post TikTok'].notna().sum()
            },
            'boolean_fields': self._analyze_boolean_fields(df),
            'data_quality_score': 0.0
        }

        # Calculate quality score
        quality_factors = []

        # High score for unique names
        name_ratio = validation['unique_names'] / len(df)
        quality_factors.append(name_ratio)

        # High score for data coverage
        date_coverage = len(validation['date_coverage']) / 4  # Expecting 4 months
        quality_factors.append(date_coverage)

        # High score for non-null platforms
        fb_coverage = validation['platform_distribution']['facebook'] / len(df)
        quality_factors.append(fb_coverage)

        validation['data_quality_score'] = sum(quality_factors) / len(quality_factors) * 100

        return validation

    def _analyze_boolean_fields(self, df: pd.DataFrame) -> Dict[str, Any]:
        """Analyze boolean-like fields in the data."""
        analysis = {}

        for field in ['FB Like', 'FB Comentar', 'FB Compartir', 'TT Like', 'TT Comentar', 'TT Compartir']:
            if field in df.columns:
                value_counts = df[field].value_counts(dropna=False)

                # Count SI/NO values vs null
                si_count = (df[field] == 'SI').sum()
                no_count = (df[field] == 'NO').sum()
                null_count = df[field].isna().sum()

                analysis[field] = {
                    'si_count': int(si_count),
                    'no_count': int(no_count),
                    'null_count': int(null_count),
                    'total': len(df),
                    'si_percentage': round(si_count / len(df) * 100, 2),
                    'consistency': 'HIGH' if null_count < 0.1 * len(df) else 'MEDIUM' if null_count < 0.5 * len(df) else 'LOW'
                }

        return analysis

    def transform_excel_to_database(self, df: pd.DataFrame) -> Tuple[List[Dict], List[Dict], List[Dict]]:
        """Transform Excel data to PostgreSQL format."""
        print("🔄 Transforming data for PostgreSQL insertion")

        social_accounts = []
        publications = []
        interactions = []

        # Process each row
        for _, row in df.iterrows():
            try:
                # Extract social media account data
                account = self._create_social_account_from_row(row)
                if account:
                    social_accounts.append(account)

                # Extract publication data
                publication = self._create_publication_from_row(row, account['id'] if account else None)
                if publication:
                    publications.append(publication)

                # Extract interaction data
                row_interactions = self._create_interactions_from_row(row, publication['id'] if publication else None)
                interactions.extend(row_interactions)

            except Exception as e:
                error_msg = f"Error processing row {row.get('Nombre Completo', 'unknown')}: {str(e)}"
                self.stats['errors'].append(error_msg)
                continue

        print(f"✓ Transformed {len(social_accounts)} accounts, {len(publications)} publications, {len(interactions)} interactions")
        return social_accounts, publications, interactions

    def _create_social_account_from_row(self, row: pd.Series) -> Dict[str, Any]:
        """Create social media account from Excel row."""
        # Determine platform based on available data
        platform = self._determine_platform_from_row(row)

        # Skip if no valid platform data
        if platform == 'UNKNOWN':
            return None

        return {
            'id': str(uuid.uuid4()),
            'platform': platform,
            'full_name': row['Nombre Completo'],
            'username': self._extract_username_from_url(row[f'Post {platform}']),
            'profile_url': row[f'Post {platform}'],
            'is_active': True,
            'created_at': datetime.now().isoformat(),
            'updated_at': datetime.now().isoformat()
        }

    def _create_publication_from_row(self, row: pd.Series, account_id: str) -> Dict[str, Any]:
        """Create publication from Excel row."""
        platform = self._determine_platform_from_row(row)

        if platform == 'UNKNOWN':
            return None

        # Generate external post ID
        external_post_id = f"{platform}_{row['Nombre Completo']}_{int(row['  n'])}"

        return {
            'id': str(uuid.uuid4()),
            'social_account_id': account_id,
            'post_type': f'{platform}_POST' if platform == 'FACEBOOK' else f'{platform}_VIDEO',
            'external_post_id': external_post_id,
            'external_url': row[f'Post {platform}'],
            'post_date': row['Fecha de Publicaci�n'].isoformat() if pd.notna(row['Fecha de Publicaci�n']) else None,
            'engagement_date': datetime.now().date().isoformat(),
            'engagement_metrics': {
                'total_fb': int(row['Total FB']) if pd.notna(row['Total FB']) else 0,
                'total_tt': int(row['Total TT']) if pd.notna(row['Total TT']) else 0
            },
            'created_at': datetime.now().isoformat(),
            'updated_at': datetime.now().isoformat()
        }

    def _create_interactions_from_row(self, row: pd.Series, publication_id: str) -> List[Dict]:
        """Create interactions from Excel row."""
        interactions = []
        platform = self._determine_platform_from_row(row)

        # Create interaction for each type (like, comment, share)
        interaction_types = []

        if platform == 'FACEBOOK':
            interaction_types = ['LIKE', 'COMMENT', 'SHARE']
            like_field = 'FB Like'
        elif platform == 'TIKTOK':
            interaction_types = ['LIKE', 'COMMENT', 'SHARE']
            like_field = 'TT Like'
        else:
            return interactions

        for interaction_type in interaction_types:
            try:
                is_positive = self._interpret_boolean_value(row[like_field])

                interaction = {
                    'id': str(uuid.uuid4()),
                    'publication_id': publication_id,
                    'interaction_type': interaction_type,
                    'platform': platform,
                    'interaction_date': row['Fecha de Publicaci�n'].isoformat() if pd.notna(row['Fecha de Publicaci�n']) else None,
                    'is_positive': is_positive,
                    'raw_payload': {
                        'excel_row': int(row['  n']),
                        'original_field': like_field,
                        'raw_value': row[like_field] if pd.notna(row[like_field]) else None
                    },
                    'created_at': datetime.now().isoformat(),
                    'updated_at': datetime.now().isoformat()
                }

                interactions.append(interaction)

            except Exception as e:
                # Log individual interaction errors but continue
                self.stats['errors'].append(f"Error creating interaction {interaction_type} for row {row['Nombre Completo']}: {str(e)}")
                continue

        return interactions

    def _determine_platform_from_row(self, row: pd.Series) -> str:
        """Determine platform from Excel row data."""
        facebook_url = row['Post Facebook']
        tiktok_url = row['Post TikTok']

        # Check which platform URLs are present
        has_facebook = pd.notna(facebook_url) and str(facebook_url).strip()
        has_tiktok = pd.notna(tiktok_url) and str(tiktok_url).strip()

        if has_facebook and not has_tiktok:
            return 'FACEBOOK'
        elif has_tiktok and not has_facebook:
            return 'TIKTOK'
        elif has_facebook and has_tiktok:
            # Both present - prioritize Facebook based on data characteristics
            return 'FACEBOOK'
        else:
            return 'UNKNOWN'

    def _extract_username_from_url(self, url: Any) -> str:
        """Extract username from URL."""
        if pd.isna(url) or not str(url).strip():
            return None

        try:
            # Basic URL parsing to extract username
            url_str = str(url)
            if 'facebook.com/' in url_str:
                parts = url_str.split('facebook.com/')
                if len(parts) > 1:
                    username = parts[1].split('/')[0]
                    return username if username else None
            elif 'tiktok.com/@' in url_str:
                parts = url_str.split('tiktok.com/@')
                if len(parts) > 1:
                    username = parts[1].split('/')[0]
                    return username if username else None
        except Exception:
            pass

        return None

    def _interpret_boolean_value(self, value: Any) -> bool:
        """Interpret Excel boolean values to Python booleans."""
        if pd.isna(value) or not str(value).strip():
            return None

        value_str = str(value).strip().upper()

        if value_str == 'SI':
            return True
        elif value_str == 'NO':
            return False
        else:
            # Try to interpret as boolean
            try:
                return bool(value_str)
            except:
                return None

    @contextmanager
    def database_transaction(self):
        """Context manager for database transactions."""
        try:
            with self.engine.begin() as connection:
                yield connection
            print("✓ Transaction completed successfully")
        except Exception as e:
            error_msg = f"Database transaction failed: {str(e)}"
            self.stats['errors'].append(error_msg)
            raise Exception(error_msg)

    def load_to_postgresql(self, social_accounts: List[Dict], publications: List[Dict], interactions: List[Dict]):
        """Load transformed data to PostgreSQL."""
        print(f"📥 Loading {len(social_accounts)} accounts, {len(publications)} publications, {len(interactions)} interactions")

        with self.database_transaction() as conn:
            # Insert social accounts
            if social_accounts:
                self._batch_insert_accounts(conn, social_accounts)

            # Insert publications
            if publications:
                self._batch_insert_publications(conn, publications)

            # Insert interactions
            if interactions:
                self._batch_insert_interactions(conn, interactions)

            # Log completion
            self._log_migration("DATA_LOADING", {
                'accounts_loaded': len(social_accounts),
                'publications_loaded': len(publications),
                'interactions_loaded': len(interactions)
            })

    def _batch_insert_accounts(self, conn, accounts: List[Dict]):
        """Batch insert social accounts."""
        query = sql.SQL("""
            INSERT INTO social_media_accounts (
                id, platform, full_name, username, profile_url,
                is_active, created_at, updated_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (id) DO NOTHING
        """)

        values = [
            (
                account['id'],
                account['platform'],
                account['full_name'],
                account.get('username'),
                account.get('profile_url'),
                account['is_active'],
                account['created_at'],
                account['updated_at']
            )
            for account in accounts
        ]

        execute_batch(conn, query, values)
        self.stats['accounts_created'] = len(accounts)
        print(f"✓ Inserted {len(accounts)} social accounts")

    def _batch_insert_publications(self, conn, publications: List[Dict]):
        """Batch insert publications."""
        query = sql.SQL("""
            INSERT INTO publications (
                id, social_account_id, post_type, external_post_id,
                external_url, post_date, engagement_date, engagement_metrics,
                created_at, updated_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (id) DO NOTHING
        """)

        values = [
            (
                pub['id'],
                pub['social_account_id'],
                pub['post_type'],
                pub['external_post_id'],
                pub['external_url'],
                pub.get('post_date'),
                pub.get('engagement_date'),
                json.dumps(pub['engagement_metrics']),
                pub['created_at'],
                pub['updated_at']
            )
            for pub in publications
        ]

        execute_batch(conn, query, values)
        self.stats['publications_created'] = len(publications)
        print(f"✓ Inserted {len(publications)} publications")

    def _batch_insert_interactions(self, conn, interactions: List[Dict]):
        """Batch insert interactions."""
        query = sql.SQL("""
            INSERT INTO social_interactions (
                id, publication_id, interaction_type, platform,
                interaction_date, is_positive, raw_payload,
                created_at, updated_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (id) DO NOTHING
        """)

        values = [
            (
                interaction['id'],
                interaction['publication_id'],
                interaction['interaction_type'],
                interaction['platform'],
                interaction.get('interaction_date'),
                interaction['is_positive'],
                json.dumps(interaction.get('raw_payload', {})),
                interaction['created_at'],
                interaction['updated_at']
            )
            for interaction in interactions
        ]

        execute_batch(conn, query, values)
        self.stats['interactions_created'] = len(interactions)
        print(f"✓ Inserted {len(interactions)} interactions")

    def _log_migration(self, migration_type: str, details: Dict[str, Any]):
        """Log migration progress."""
        log_entry = {
            'migration_id': self.migration_id,
            'type': migration_type,
            'timestamp': datetime.now().isoformat(),
            'details': details
        }

        # In a real implementation, this would write to a logging table
        print(f"📝 Log: {migration_type} - {details}")

    def run_migration(self, excel_path: str, db_config: Dict[str, str]) -> Dict[str, Any]:
        """Run the complete migration process."""
        print(f"🚀 Starting migration of {excel_path}")
        print(f"📋 Migration ID: {self.migration_id}")

        try:
            # Initialize database connection
            self.connect_to_database()

            # Phase 1: Extract Excel data
            df, validation_results = self.extract_excel_data(excel_path)

            # Display validation results
            print(f"📊 Data validation results:")
            print(f"  - Quality score: {validation_results['data_quality_score']:.1f}%")
            print(f"  - Unique individuals: {validation_results['unique_names']}")
            print(f"  - Platform distribution: Facebook={validation_results['platform_distribution']['facebook']}, TikTok={validation_results['platform_distribution']['tiktok']}")

            # Phase 2: Transform data
            social_accounts, publications, interactions = self.transform_excel_to_database(df)

            # Phase 3: Load to PostgreSQL
            self.load_to_postgresql(social_accounts, publications, interactions)

            # Generate summary
            summary = {
                'migration_id': self.migration_id,
                'status': 'completed',
                'source_file': excel_path,
                'records_processed': len(df),
                'accounts_created': self.stats['accounts_created'],
                'publications_created': self.stats['publications_created'],
                'interactions_created': self.stats['interactions_created'],
                'errors_count': len(self.stats['errors']),
                'errors': self.stats['errors'],
                'validation': validation_results
            }

            print(f"\n✅ Migration completed successfully!")
            print(f"📈 Summary: {summary}")

            # Save migration report
            self._save_migration_report(summary)

            return summary

        except Exception as e:
            error_msg = f"Migration failed: {str(e)}"
            print(f"❌ {error_msg}")

            # Log failure
            self._log_migration("MIGRATION_FAILED", {'error': error_msg})

            summary = {
                'migration_id': self.migration_id,
                'status': 'failed',
                'error': error_msg,
                'records_processed': len(df) if 'df' in locals() else 0,
                'accounts_created': self.stats['accounts_created'],
                'publications_created': self.stats['publications_created'],
                'interactions_created': self.stats['interactions_created'],
                'errors_count': len(self.stats['errors']) + 1,
                'errors': self.stats['errors'] + [error_msg]
            }

            self._save_migration_report(summary)
            return summary

        finally:
            self.disconnect_from_database()

    def _save_migration_report(self, summary: Dict[str, Any]):
        """Save migration report to JSON file."""
        report_path = f"D:\Doc GAMEA\Documents\GitHub\Control RRSS\migration_report_{self.migration_id[:8]}.json"

        try:
            with open(report_path, 'w', encoding='utf-8') as f:
                json.dump(summary, f, indent=2, default=str)

            print(f"📄 Migration report saved to: {report_path}")

        except Exception as e:
            print(f"⚠ Warning: Could not save migration report: {str(e)}")


def main():
    """Main migration function."""
    # Database configuration - update as needed
    db_config = {
        'host': 'localhost',
        'port': '5432',
        'database': 'gamea_social_monitor',
        'user': 'postgres',
        'password': 'your_password_here'  # Change this to your actual password
    }

    # Excel file path
    excel_path = r'D:\Doc GAMEA\Documents\GitHub\Control RRSS\DAtos_Normalizados_Img_Coorporativa.xlsx'

    print("🎯 GAMEA Social Media Data Migration")
    print("=" * 50)
    print(f"📁 Excel file: {excel_path}")
    print(f"🗄️  Database: {db_config['database']}@{db_config['host']}:{db_config['port']}")
    print("=" * 50)

    # Create and run migrator
    migrator = SocialMediaDataMigrator(db_config)

    try:
        result = migrator.run_migration(excel_path, db_config)

        if result['status'] == 'completed':
            print("\n🎉 Migration completed successfully!")
            print("✅ All social media data has been migrated to PostgreSQL.")
        else:
            print(f"\n❌ Migration failed: {result.get('error', 'Unknown error')}")

    except Exception as e:
        print(f"\n💥 Critical migration error: {str(e)}")
        return 1

    return 0


if __name__ == "__main__":
    exit(main())