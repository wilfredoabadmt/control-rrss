/*
PostgreSQL Migration Plan for Social Media Data

This SQL script creates the database schema for migrating
the 4,821 records from DAtos_Normalizados_Img_Coorporativa.xlsx
to the PostgreSQL database in the GAMEA Social Monitor system.
*/n

-- Enable required extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- Create social_media_accounts table
CREATE TABLE IF NOT EXISTS social_media_accounts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    platform VARCHAR(50) NOT NULL CHECK (platform IN ('FACEBOOK', 'TIKTOK')),
    platform_user_id VARCHAR(255), -- Platform-specific identifier
    full_name VARCHAR(500) NOT NULL,
    username VARCHAR(255),
    profile_url TEXT,
    platform_account_type VARCHAR(50) DEFAULT 'PERSONAL',
    organization_id UUID, -- References organizational_units(id) - may need to be created
    is_active BOOLEAN DEFAULT TRUE,
    metadata JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    created_by UUID, -- References users(id) - may need to be created
    updated_by UUID, -- References users(id) - may need to be created

    -- Indexes for performance
    INDEX idx_platform_active (platform, is_active),
    INDEX idx_full_name (full_name),
    INDEX idx_platform_user_id (platform, platform_user_id)
);

-- Create publications table
CREATE TABLE IF NOT EXISTS publications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    social_account_id UUID NOT NULL,
    post_type VARCHAR(50) NOT NULL CHECK (post_type IN ('FACEBOOK_POST', 'TIKTOK_VIDEO')),
    external_post_id VARCHAR(255) NOT NULL UNIQUE,
    external_url TEXT NOT NULL,
    media_urls TEXT[] DEFAULT '{}'::text[],
    post_date TIMESTAMP WITH TIME ZONE,
    engagement_date DATE,
    engagement_metrics JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    created_by UUID,
    updated_by UUID,

    -- Foreign key constraints
    CONSTRAINT fk_publications_social_account
        FOREIGN KEY (social_account_id)
        REFERENCES social_media_accounts(id)
        ON DELETE CASCADE,

    -- Indexes for performance
    INDEX idx_account_post_date (social_account_id, post_date),
    INDEX idx_post_date (post_date),
    INDEX idx_external_id (external_post_id),
    INDEX idx_platform_external_id (post_type, external_post_id)
);

-- Create social_interactions table
CREATE TABLE IF NOT EXISTS social_interactions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    publication_id UUID NOT NULL,
    interaction_type VARCHAR(50) NOT NULL CHECK (interaction_type IN ('LIKE', 'COMMENT', 'SHARE')),
    platform VARCHAR(50) NOT NULL CHECK (platform IN ('FACEBOOK', 'TIKTOK')),
    interaction_date TIMESTAMP WITH TIME ZONE,
    is_positive BOOLEAN, -- TRUE for 'SI', FALSE for empty/'NO', NULL for unknown
    raw_payload JSONB, -- Original source data from Excel
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),

    -- Foreign key constraint
    CONSTRAINT fk_interactions_publication
        FOREIGN KEY (publication_id)
        REFERENCES publications(id)
        ON DELETE CASCADE,

    -- Indexes for performance
    INDEX idx_publication_interaction (publication_id, interaction_type),
    INDEX idx_platform_date (platform, interaction_date),
    INDEX idx_is_positive (is_positive),
    INDEX idx_interaction_type_platform (interaction_type, platform)
);

-- Create organizations table (if not exists - referenced by social_media_accounts)
CREATE TABLE IF NOT EXISTS organizational_units (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    unit_name VARCHAR(255) NOT NULL,
    unit_type VARCHAR(100),
    parent_id UUID,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),

    CONSTRAINT fk_parent_unit
        FOREIGN KEY (parent_id)
        REFERENCES organizational_units(id)
        ON DELETE SET NULL,

    INDEX idx_unit_name (unit_name),
    INDEX idx_unit_type (unit_type)
);

-- Create users table (if not exists - referenced by created_by/updated_by)
CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username VARCHAR(100) NOT NULL UNIQUE,
    full_name VARCHAR(255) NOT NULL,
    email VARCHAR(255) UNIQUE,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),

    INDEX idx_username (username),
    INDEX idx_email (email)
);

-- Create indexes for better query performance
CREATE INDEX IF NOT EXISTS idx_social_accounts_full_name_platform
    ON social_media_accounts(full_name, platform);

CREATE INDEX IF NOT EXISTS idx_publications_date_range
    ON publications(post_date)
    WHERE post_date IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_interactions_positive_date
    ON social_interactions(is_positive, interaction_date)
    WHERE is_positive IS NOT NULL;

-- Create views for common reporting scenarios

-- View: Platform Summary
CREATE OR REPLACE VIEW platform_summary AS
SELECT
    s.platform,
    COUNT(DISTINCT s.id) as account_count,
    COUNT(DISTINCT p.id) as publication_count,
    COUNT(DISTINCT si.id) as interaction_count,
    COUNT(CASE WHEN si.is_positive = TRUE THEN 1 END) as positive_interactions,
    COUNT(CASE WHEN si.is_positive = FALSE THEN 1 END) as negative_interactions
FROM
    social_media_accounts s
    LEFT JOIN publications p ON s.id = p.social_account_id
    LEFT JOIN social_interactions si ON p.id = si.publication_id
GROUP BY s.platform;

-- View: Monthly Performance
CREATE OR REPLACE VIEW monthly_performance AS
SELECT
    EXTRACT(YEAR FROM p.post_date) as year,
    EXTRACT(MONTH FROM p.post_date) as month,
    s.platform,
    COUNT(DISTINCT p.id) as publications,
    COUNT(DISTINCT si.id) as total_interactions,
    COUNT(CASE WHEN si.is_positive = TRUE THEN 1 END) as positive_interactions,
    ROUND(COUNT(CASE WHEN si.is_positive = TRUE THEN 1 END) * 100.0 / NULLIF(COUNT(DISTINCT si.id), 0), 2) as positive_percentage
FROM
    publications p
    JOIN social_media_accounts s ON p.social_account_id = s.id
    LEFT JOIN social_interactions si ON p.id = si.publication_id
WHERE
    p.post_date IS NOT NULL
GROUP BY
    EXTRACT(YEAR FROM p.post_date),
    EXTRACT(MONTH FROM p.post_date),
    s.platform
ORDER BY
    year, month, platform;

-- Create stored procedures for data insertion

-- Procedure: Insert or get social media account
CREATE OR REPLACE PROCEDURE insert_or_get_social_account(
    p_platform VARCHAR,
    p_full_name VARCHAR,
    p_username VARCHAR DEFAULT NULL,
    p_profile_url TEXT DEFAULT NULL,
    p_organization_id UUID DEFAULT NULL,
    p_created_by UUID DEFAULT NULL
)
LANGUAGE plpgsql
AS $$
DECLARE
    account_id UUID;
BEGIN
    -- Check if account exists
    SELECT id INTO account_id
    FROM social_media_accounts
    WHERE platform = p_platform AND full_name = p_full_name;

    IF account_id IS NULL THEN
        -- Create new account
        INSERT INTO social_media_accounts (
            platform, full_name, username, profile_url,
            organization_id, created_by, created_at, updated_at
        ) VALUES (
            p_platform, p_full_name, p_username, p_profile_url,
            p_organization_id, p_created_by, NOW(), NOW()
        ) RETURNING id INTO account_id;
    END IF;

    RETURN QUERY SELECT account_id;
END;
$$;

-- Procedure: Bulk insert social interactions
CREATE OR REPLACE PROCEDURE bulk_insert_interactions(
    p_interactions JSONB
)
LANGUAGE plpgsql
AS $$
DECLARE
    interaction_record JSONB;
    account_id UUID;
    publication_id UUID;
BEGIN
    -- Process each interaction
    FOR interaction_record IN SELECT * FROM jsonb_array_elements(p_interactions)
    LOOP
        -- Extract data from JSON
        account_id := interaction_record->>'social_account_id';
        publication_id := interaction_record->>'publication_id';

        -- Insert interaction
        INSERT INTO social_interactions (
            publication_id,
            interaction_type,
            platform,
            interaction_date,
            is_positive,
            raw_payload,
            created_at,
            updated_at
        ) VALUES (
            publication_id::UUID,
            interaction_record->>'interaction_type',
            interaction_record->>'platform',
            (interaction_record->>'interaction_date')::TIMESTAMP WITH TIME ZONE,
            CASE
                WHEN interaction_record->>'is_positive' = 'true' THEN TRUE
                WHEN interaction_record->>'is_positive' = 'false' THEN FALSE
                ELSE NULL
            END,
            interaction_record->'raw_payload',
            NOW(),
            NOW()
        );
    END LOOP;
END;
$$;

-- Create triggers for automatic timestamp updates
CREATE OR REPLACE FUNCTION update_modified_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Apply triggers to all tables
CREATE TRIGGER trigger_social_media_accounts_update
    BEFORE UPDATE ON social_media_accounts
    FOR EACH ROW EXECUTE FUNCTION update_modified_column();

CREATE TRIGGER trigger_publications_update
    BEFORE UPDATE ON publications
    FOR EACH ROW EXECUTE FUNCTION update_modified_column();

CREATE TRIGGER trigger_social_interactions_update
    BEFORE UPDATE ON social_interactions
    FOR EACH ROW EXECUTE FUNCTION update_modified_column();

CREATE TRIGGER trigger_organizational_units_update
    BEFORE UPDATE ON organizational_units
    FOR EACH ROW EXECUTE FUNCTION update_modified_column();

CREATE TRIGGER trigger_users_update
    BEFORE UPDATE ON users
    FOR EACH ROW EXECUTE FUNCTION update_modified_column();

-- Create audit table for migration tracking
CREATE TABLE IF NOT EXISTS migration_audit (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    migration_type VARCHAR(100) NOT NULL,
    source_file VARCHAR(500),
    record_count INTEGER,
    start_time TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    end_time TIMESTAMP WITH TIME ZONE,
    status VARCHAR(50) DEFAULT 'IN_PROGRESS', -- 'IN_PROGRESS', 'COMPLETED', 'FAILED'
);

COMMENT ON TABLE social_media_accounts IS 'Social media platform accounts for GAMEA system';
COMMENT ON TABLE publications IS 'Social media posts and publications';
COMMENT ON TABLE social_interactions IS 'Interactions on social media posts (likes, comments, shares)';
COMMENT ON TABLE organizational_units IS 'Organization structure units';
COMMENT ON TABLE users IS 'System users';

-- Grant permissions (adjust as needed for your environment)
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO postgres;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO postgres;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO postgres;

-- Create role for read-only access
CREATE ROLE social_media_reader LOGIN PASSWORD 'temp_password_change_me';
GRANT SELECT ON ALL TABLES IN SCHEMA public TO social_media_reader;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO social_media_reader;

-- Commit the migration
sIGNAL LOG NOTICE 'PostgreSQL schema migration completed successfully!';
SIGNAL LOG NOTICE 'Ready to receive data from Excel migration script.';