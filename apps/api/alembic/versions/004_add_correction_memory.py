"""Add correction memory tables for learning from human corrections.

Revision ID: 004
Revises: 003
Create Date: 2026-01-27

This migration adds:
- corrections: Human corrections for matching improvement
- correction_embeddings: Vector embeddings for similarity matching
- admin_thresholds: Configurable thresholds per program/field
- daily_metrics: Aggregated daily metrics for monitoring

Implements Section 6.5 Correction Memory learning mechanism.
"""

from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector

# revision identifiers
revision = "004"
down_revision = "003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ==========================================
    # Corrections table - stores human corrections
    # ==========================================
    op.create_table(
        "corrections",
        sa.Column("id", sa.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        # Source match that was corrected
        sa.Column("match_id", sa.UUID(), sa.ForeignKey("app.matches.id", ondelete="SET NULL"), nullable=True),
        sa.Column("document_id", sa.UUID(), sa.ForeignKey("app.documents.id", ondelete="SET NULL"), nullable=True),
        # Original values
        sa.Column("original_text", sa.Text(), nullable=False, comment="Original extracted text"),
        sa.Column("original_course_id", sa.UUID(), sa.ForeignKey("app.reference_courses.id", ondelete="SET NULL"), nullable=True),
        # Corrected values
        sa.Column("corrected_text", sa.Text(), nullable=True, comment="Corrected text (if text correction)"),
        sa.Column("corrected_course_id", sa.UUID(), sa.ForeignKey("app.reference_courses.id", ondelete="SET NULL"), nullable=True),
        # Classification
        sa.Column("correction_type", sa.String(50), nullable=False, comment="text, course, grade, reject"),
        sa.Column("field_type", sa.String(50), nullable=False, comment="subject, grade, institution, etc."),
        sa.Column("program", sa.String(100), nullable=True, comment="Program context for scoped matching"),
        # Status and quality
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("is_verified", sa.Boolean(), nullable=False, server_default=sa.text("false"), comment="Admin-verified correction"),
        sa.Column("usage_count", sa.Integer(), nullable=False, server_default=sa.text("0"), comment="Times this correction was applied"),
        sa.Column("success_rate", sa.Float(), nullable=True, comment="Success rate when applied (0-1)"),
        # Audit
        sa.Column("created_by", sa.String(100), nullable=False, comment="Keycloak user ID"),
        sa.Column("verified_by", sa.String(100), nullable=True, comment="Admin who verified"),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        schema="app",
    )

    # Indexes for efficient querying
    op.create_index("ix_corrections_field_type", "corrections", ["field_type"], schema="app")
    op.create_index("ix_corrections_program", "corrections", ["program"], schema="app")
    op.create_index("ix_corrections_is_active", "corrections", ["is_active"], schema="app")
    op.create_index("ix_corrections_created_by", "corrections", ["created_by"], schema="app")

    # Trigram index for text similarity fallback
    op.execute("""
        CREATE INDEX ix_corrections_original_text_trgm
        ON app.corrections
        USING gin (original_text gin_trgm_ops);
    """)

    # ==========================================
    # Correction embeddings for vector similarity
    # ==========================================
    op.create_table(
        "correction_embeddings",
        sa.Column("id", sa.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("correction_id", sa.UUID(), sa.ForeignKey("app.corrections.id", ondelete="CASCADE"), nullable=False),
        sa.Column("embedding_type", sa.String(50), nullable=False, comment="original, corrected"),
        sa.Column("embedding", Vector(384), nullable=False, comment="MiniLM-L12-v2 384-dim vector"),
        sa.Column("model_name", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        schema="app",
    )

    # IVFFlat index for similarity search
    op.execute("""
        CREATE INDEX ix_correction_embeddings_vector
        ON app.correction_embeddings
        USING ivfflat (embedding vector_cosine_ops)
        WITH (lists = 100);
    """)

    # ==========================================
    # Admin thresholds - configurable per program/field
    # ==========================================
    op.create_table(
        "admin_thresholds",
        sa.Column("id", sa.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        # Scope (null = global default)
        sa.Column("program", sa.String(100), nullable=True, comment="Specific program or NULL for global"),
        sa.Column("field_type", sa.String(50), nullable=True, comment="Specific field or NULL for all"),
        # Thresholds (Section 6.4)
        sa.Column("threshold_high", sa.Float(), nullable=False, server_default=sa.text("85.0"), comment="HIGH tier minimum"),
        sa.Column("threshold_medium", sa.Float(), nullable=False, server_default=sa.text("60.0"), comment="MEDIUM tier minimum"),
        # Correction memory thresholds (Section 6.5)
        sa.Column("correction_auto_apply", sa.Float(), nullable=False, server_default=sa.text("98.0"), comment=">= this similarity: auto-apply correction"),
        sa.Column("correction_boost_min", sa.Float(), nullable=False, server_default=sa.text("90.0"), comment=">= this similarity: boost confidence"),
        sa.Column("correction_boost_max", sa.Float(), nullable=False, server_default=sa.text("98.0"), comment="< this similarity: boost confidence"),
        sa.Column("correction_boost_value", sa.Float(), nullable=False, server_default=sa.text("10.0"), comment="Points to add for boost"),
        # Audit sampling
        sa.Column("audit_sample_rate", sa.Float(), nullable=False, server_default=sa.text("0.05"), comment="% of HIGH tier to sample for audit"),
        # Audit
        sa.Column("modified_by", sa.String(100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        schema="app",
    )

    # Unique constraint for program/field combination
    op.create_index(
        "ix_admin_thresholds_scope",
        "admin_thresholds",
        ["program", "field_type"],
        unique=True,
        schema="app",
        postgresql_where=sa.text("program IS NOT NULL OR field_type IS NOT NULL"),
    )

    # Insert global defaults
    op.execute("""
        INSERT INTO app.admin_thresholds 
            (program, field_type, threshold_high, threshold_medium, correction_auto_apply, correction_boost_min, correction_boost_max, correction_boost_value, audit_sample_rate)
        VALUES 
            (NULL, NULL, 85.0, 60.0, 98.0, 90.0, 98.0, 10.0, 0.05);
    """)

    # ==========================================
    # Daily metrics for monitoring and trends
    # ==========================================
    op.create_table(
        "daily_metrics",
        sa.Column("id", sa.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("metric_date", sa.Date(), nullable=False),
        sa.Column("program", sa.String(100), nullable=True, comment="NULL for global metrics"),
        # Volume metrics
        sa.Column("documents_processed", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("matches_created", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("corrections_applied", sa.Integer(), nullable=False, server_default=sa.text("0")),
        # Tier distribution
        sa.Column("tier_high_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("tier_medium_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("tier_low_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        # Quality metrics
        sa.Column("avg_confidence", sa.Float(), nullable=True),
        sa.Column("avg_ocr_score", sa.Float(), nullable=True),
        sa.Column("avg_semantic_score", sa.Float(), nullable=True),
        # Validation metrics
        sa.Column("validations_total", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("validations_approved", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("validations_corrected", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("validations_rejected", sa.Integer(), nullable=False, server_default=sa.text("0")),
        # Correction memory effectiveness
        sa.Column("corrections_auto_applied", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("corrections_boosted", sa.Integer(), nullable=False, server_default=sa.text("0")),
        # Timestamps
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        schema="app",
    )

    # Unique constraint for date/program
    op.create_index(
        "ix_daily_metrics_date_program",
        "daily_metrics",
        ["metric_date", "program"],
        unique=True,
        schema="app",
    )

    # Add audit_selected column to matches for 5% sampling
    op.add_column(
        "matches",
        sa.Column("audit_selected", sa.Boolean(), nullable=False, server_default=sa.text("false"), comment="Selected for 5% audit sample"),
        schema="app",
    )
    op.create_index("ix_matches_audit_selected", "matches", ["audit_selected"], schema="app")

    # Add correction_applied_id to track which correction was used
    op.add_column(
        "matches",
        sa.Column(
            "correction_applied_id",
            sa.UUID(),
            sa.ForeignKey("app.corrections.id", ondelete="SET NULL"),
            nullable=True,
            comment="Correction that was auto-applied or boosted",
        ),
        schema="app",
    )


def downgrade() -> None:
    # Remove match columns
    op.drop_column("matches", "correction_applied_id", schema="app")
    op.drop_index("ix_matches_audit_selected", table_name="matches", schema="app")
    op.drop_column("matches", "audit_selected", schema="app")

    # Drop tables in reverse order
    op.drop_table("daily_metrics", schema="app")
    op.drop_table("admin_thresholds", schema="app")
    op.drop_table("correction_embeddings", schema="app")
    op.drop_table("corrections", schema="app")
