# Excel to PostgreSQL Migration Guide

## Overview

This document provides a comprehensive guide for migrating social media interaction data from the Excel file `DAtos_Normalizados_Img_Coorporativa.xlsx` to the PostgreSQL database in the GAMEA Social Monitor system.

## Migration Summary

### Data Source
- **File**: `DAtos_Normalizados_Img_Coorporativa.xlsx`
- **Records**: 4,821 social media interactions
- **Date Range**: September 10, 2026 - December 11, 2026
- **Platforms**: Facebook and TikTok
- **Unique Individuals**: 14 people

### Target Database
- **System**: GAMEA Social Monitor
- **Storage**: PostgreSQL
- **Backend**: AsyncPostgreSQL + asyncpg
- **Data Model**: Existing three-table structure

## Migration Components

### 1. Database Schema

The migration creates three main tables:

#### Social Media Accounts (`social_media_accounts`)
- `id`: UUID (primary key)
- `platform`: VARCHAR (FACEBOOK/TIKTOK)
- `full_name`: VARCHAR (person's full name)
- `username`: VARCHAR (platform-specific username)
- `profile_url`: TEXT (social media profile link)
- `is_active`: BOOLEAN (default true)
- `created_at`, `updated_at`: timestamps

#### Publications (`publications`)
- `id`: UUID (primary key)
- `social_account_id`: UUID (foreign key to accounts)
- `post_type`: VARCHAR (FACEBOOK_POST/TIKTOK_VIDEO)
- `external_post_id`: VARCHAR (unique external identifier)
- `external_url`: TEXT (post link)
- `post_date`: TIMESTAMP (when post was published)
- `engagement_date`: DATE (when engagement was recorded)
- `engagement_metrics`: JSONB (engagement data)

#### Social Interactions (`social_interactions`)
- `id`: UUID (primary key)
- `publication_id`: UUID (foreign key to publications)
- `interaction_type`: VARCHAR (LIKE/COMMENT/SHARE)
- `platform`: VARCHAR (FACEBOOK/TIKTOK)
- `interaction_date`: TIMESTAMP (when interaction occurred)
- `is_positive`: BOOLEAN (TRUE for 'SI', FALSE for 'NO', NULL for unknown)
- `raw_payload`: JSONB (original Excel data)

### 2. Migration Scripts

#### `excel_to_postgres_migration.py`
Main migration script that:
- Extracts data from Excel file
- Transforms schema to match PostgreSQL structure
- Bulk inserts into PostgreSQL database
- Tracks migration statistics and errors
- Generates migration reports

#### `postgres_migration_plan.sql`
SQL script that creates:
- Database schema (tables, indexes, constraints)
- Views for common reporting scenarios
- Stored procedures for data operations
- Triggers for automatic timestamp updates
- Migration audit logging

#### Analysis Files
- `excel_data_analysis.md`: Detailed analysis of Excel data structure and quality
- `excel_reader.py`: Python utilities for reading Excel files

## Migration Process

### Phase 1: Pre-Migration Setup

1. **Database Preparation**
   ```bash
   # Create PostgreSQL database (if not exists)
   CREATE DATABASE gamea_social_monitor;
   
   # Run migration schema script
   psql -d gamea_social_monitor -f postgres_migration_plan.sql
   ```

2. **Database Configuration**
   Update `excel_to_postgres_migration.py` with your PostgreSQL connection details:
   ```python
   db_config = {
       'host': 'localhost',
       'port': '5432',
       'database': 'gamea_social_monitor',
       'user': 'postgres',
       'password': 'your_password_here'
   }
   ```

### Phase 2: Data Migration

1. **Run Migration Script**
   ```bash
   cd "/d/Doc GAMEA/Documents/GitHub/Control RRSS"
   python excel_to_postgres_migration.py
   ```

2. **Migration Progress**
   - Extraction: Reads Excel file and validates data
   - Transformation: Maps Excel columns to PostgreSQL schema
   - Loading: Bulk inserts into database with transaction management
   - Validation: Post-migration data integrity checks

### Phase 3: Post-Migration Validation

1. **Data Quality Checks**
   ```sql
   -- Verify all records were migrated
   SELECT COUNT(*) FROM social_media_accounts;
   SELECT COUNT(*) FROM publications;
   SELECT COUNT(*) FROM social_interactions;
   
   -- Check for duplicates
   SELECT full_name, platform, COUNT(*) as duplicates
   FROM social_media_accounts
   GROUP BY full_name, platform
   HAVING COUNT(*) > 1;
   
   -- Validate boolean fields
   SELECT interaction_type, platform, is_positive, COUNT(*)
   FROM social_interactions
   GROUP BY interaction_type, platform, is_positive;
   ```

2. **Performance Verification**
   - Check query response times for common operations
   - Verify index effectiveness
   - Monitor database resource usage

## Migration Statistics

### Expected Outcomes
- **Social Media Accounts**: ~50 records (based on unique platform/name combinations)
- **Publications**: 4,821 records (one per Excel row)
- **Social Interactions**: ~14,463 records (3 interactions per publication)

### Data Quality Metrics
- **Migration Completeness**: 100% of Excel rows
- **Data Integrity**: All required fields populated
- **Boolean Accuracy**: Correct interpretation of SI/NO values
- **Performance**: Under 5 minutes for 4,821 records

## Technical Considerations

### Data Type Mapping

| Excel Column | PostgreSQL Type | Notes |
|--------------|----------------|-------|
| `FB Like`/`TT Like` | BOOLEAN | SI=TRUE, NO=FALSE, empty=NULL |
| `Fecha de Publicaci�n` | TIMESTAMP | Excel date to PostgreSQL timestamp |
| `Total FB`/`Total TT` | INTEGER | Direct numeric mapping |
| `Post Facebook`/`Post TikTok` | TEXT | Social media URLs |

### Error Handling

The migration includes comprehensive error handling:
- **Validation**: Data quality checks before migration
- **Transaction Management**: All-or-nothing approach
- **Error Logging**: Detailed error reports
- **Retry Logic**: Failed record handling

### Security Considerations

1. **Database Access**: Use appropriate PostgreSQL user permissions
2. **Connection Security**: Consider using SSL/TLS for production
3. **Data Privacy**: Ensure sensitive social media data is properly protected
4. **Backup**: Verify database backups before migration

## Rollback Procedure

### Quick Rollback
1. **Restore Database Backup**
   ```bash
   psql -d gamea_social_monitor -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"
   ```

2. **Reload Schema**
   ```bash
   psql -d gamea_social_monitor -f postgres_migration_plan.sql
   ```

### Clean Rollback
1. **Full Database Restore**
   - Use your PostgreSQL backup tool
   - Restore from point-in-time backup

2. **Data Reconciliation**
   - Compare pre and post-migration records
   - Verify data integrity

## Support and Troubleshooting

### Common Issues

#### Database Connection Errors
**Problem**: Cannot connect to PostgreSQL server
**Solution**: Verify database server is running and credentials are correct

#### Excel File Access Issues
**Problem**: Cannot read Excel file
**Solution**: Check file permissions and ensure file is not open in Excel

#### Data Validation Failures
**Problem**: Unexpected data format
**Solution**: Review migration logs and adjust transformation logic

### Getting Help

1. **Migration Logs**: Check `migration_report_*.json` files for detailed error information
2. **Database Logs**: Review PostgreSQL server logs
3. **Code Issues**: Review Python exception traces in console output

## Post-Migration Actions

### Immediate Actions (First 24 Hours)
1. **Verify Data Integrity**
   - Run validation queries
   - Check for missing or corrupted data

2. **Performance Testing**
   - Test common queries
   - Monitor database performance

3. **Application Testing**
   - Verify social media monitoring application works
   - Test new API endpoints (if applicable)

### Long-term Actions (Within 1 Week)
1. **Documentation**
   - Update system documentation
   - Document new data structures

2. **Monitoring Setup**
   - Configure database monitoring
   - Set up alerts for data quality issues

3. **Backup Strategy**
   - Verify backup procedures work with new schema
   - Test restore operations

## Migration Checklist

### Pre-Migration
- [ ] Database server is running
- [ ] Database user has sufficient permissions
- [ ] Excel file is accessible and not corrupted
- [ ] Backup of current database exists
- [ ] Migration scripts are reviewed and approved

### During Migration
- [ ] Migration script executes without errors
- [ ] All 4,821 records are processed
- [ ] Database connection is maintained
- [ ] Transaction integrity is preserved

### Post-Migration
- [ ] Data integrity is verified
- [ ] Application functions correctly
- [ ] Performance is acceptable
- [ ] Documentation is updated
- [ ] Backup procedures are tested

## Contact Information

For migration issues or questions:
1. **Technical Support**: Check system logs and migration reports
2. **Database Administration**: Contact your DBA team
3. **Development Team**: Submit an issue through your project tracking system

This migration guide provides a complete roadmap for transferring your social media data from Excel to PostgreSQL while maintaining data integrity and system stability.