# Excel Data Analysis Report

## Data Overview

**File:** DAtos_Normalizados_Img_Coorporativa.xlsx
**Total Records:** 4,821
**Extraction Date:** 2026-12-21

### Sheet Structure
- **Sheet Name:** Datos_Normalizados (only sheet)
- **Columns:** 15 total
- **Data Quality:** High (minimal null values except for Observaciones)

### Column Analysis
1. **n** - Numeric index (4,821 non-null)
2. **Nombre Completo** - Person's full name (4,821 non-null)
3. **Fecha de Publicaci�n** - Post/publication date (4,821 non-null)
4. **Post Facebook** - Facebook post URL (4,821 non-null)
5. **FB Like** - Facebook like response (4,819 non-null)
6. **FB Comentar** - Facebook comment response (4,819 non-null)
7. **FB Compartir** - Facebook share response (4,819 non-null)
8. **Post TikTok** - TikTok post URL (828 non-null)
9. **TT Like** - TikTok like response (838 non-null)
10. **TT Comentar** - TikTok comment response (837 non-null)
11. **TT Compartir** - TikTok share response (837 non-null)
12. **Observaciones** - Observations/comments (0 non-null - completely empty)
13. **Mes** - Month period (4,821 non-null)
14. **Total FB** - Total Facebook engagement (4,821 non-null)
15. **Total TT** - Total TikTok engagement (4,821 non-null)

## Key Findings

### 1. People Analysis
- **Unique Individuals:** 14 people
- **Repetition Pattern:** All 14 individuals appear multiple times
- **Data Collection:** Multi-month tracking (September-December 2026)

### 2. Platform Distribution
- **Facebook Presence:** 100% of records (4,821/4,821)
- **TikTok Presence:** 17.2% of records (828/4,821)
- **Mixed Platform:** Some records contain both Facebook and TikTok content

### 3. Boolean Response Patterns
**FB Like/Comentar/Compartir:**
- **Positive Response (SI):** 4,819 records (99.96%)
- **Null/Empty:** 2 records (0.04%)
- **No negative values found**

**TT Like/Comentar/Compartir:**
- **Positive Response (SI):** 748 records (15.0%)
- **Negative Response (NO):** 90 records (1.8%)
- **Null/Empty:** 3,983 records (83.2%)

### 4. Engagement Metrics
**Facebook Engagement (Total FB):**
- **Range:** 0-3 interactions
- **Mean:** 3.0 (perfect engagement)
- **Distribution:** All records show engagement

**TikTok Engagement (Total TT):**
- **Range:** 0-3 interactions
- **Mean:** 0.5 (low engagement)
- **Distribution:** Many records show no engagement

### 5. Temporal Coverage
**Date Range:** September 10, 2026 - December 11, 2026 (4 months)
**Monthly Distribution:**
- September 2026: Present
- October 2026: Present
- November 2026: Present
- December 2026: Present

### 6. Data Quality Issues
1. **Boolean Field Inconsistency:** "FB Like" column only contains "SI" or null
2. **High Null Rate for TikTok:** 83.2% of TikTok fields are empty
3. **Observaciones Column:** Completely empty (0% data)
4. **Mixed Platform Data:** Some individuals have both FB and TT records

## Schema Recommendations

### Required Tables for PostgreSQL Integration

1. **social_media_accounts**
   - id: UUID (primary key)
   - platform: VARCHAR (FACEBOOK/TIKTOK)
   - full_name: VARCHAR (required)
   - profile_url: TEXT (platform-specific URL)
   - is_active: BOOLEAN (default true)

2. **publications**
   - id: UUID (primary key)
   - social_account_id: UUID (foreign key)
   - post_date: TIMESTAMP
   - external_url: TEXT (post URL)
   - engagement_metrics: JSONB (engagement data)

3. **social_interactions**
   - id: UUID (primary key)
   - publication_id: UUID (foreign key)
   - interaction_type: VARCHAR (LIKE/COMMENT/SHARE)
   - platform: VARCHAR
   - is_positive: BOOLEAN (SI/NO/empty interpretation)
   - interaction_date: TIMESTAMP

## Migration Strategy

### Phase 1: Data Extraction
- Use pandas for Excel reading
- Handle null values and type conversions
- Validate data integrity before loading

### Phase 2: Transformation
- Map Excel columns to database schema
- Convert SI/NO to boolean values
- Generate UUIDs for primary keys
- Create composite records (accounts + publications + interactions)

### Phase 3: Loading
- Use bulk insert operations
- Implement transaction management
- Create indexes for performance

### Critical Considerations
1. **Data Interpretation:** "SI" = positive interaction, empty = null/missing
2. **Platform Distinction:** Facebook vs TikTok separate handling
3. **Duplicate Prevention:** Use composite unique constraints
4. **Performance:** 4,821 records is manageable with batch processing

## Sample Record Structure

```sql
-- Social Media Account
social_media_accounts:
- id: UUID
- platform: "FACEBOOK" or "TIKTOK"
- full_name: "CLAUDIO AVENDA�O TANCARA"
- profile_url: NULL (not directly available)

-- Publication
publications:
- id: UUID
- social_account_id: UUID
- post_date: "2026-09-10"
- external_url: "Facebook/TikTok URL"
- engagement_metrics: {"total_fb": 3, "total_tt": 0}

-- Interaction
social_interactions:
- id: UUID
- publication_id: UUID
- interaction_type: "LIKE"
- platform: "FACEBOOK"
- is_positive: TRUE
- interaction_date: "2026-09-10"
```

## Success Metrics
- **Migration Completeness:** 100% of 4,821 records
- **Data Integrity:** No duplicate names within same platform
- **Schema Coverage:** All 15 Excel columns mapped appropriately
- **Performance:** Migration under 1 hour for this dataset size

## Next Steps
1. Implement extraction scripts
2. Create database schema migration
3. Build transformation logic
4. Set up testing environment
5. Execute migration
6. Post-migration validation