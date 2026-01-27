"""Add reference curriculum tables with pgvector embeddings.

Revision ID: 003
Revises: 002
Create Date: 2026-01-27

This migration adds:
- reference_courses: Curriculum metadata for matching
- reference_course_embeddings: pgvector 384-dim embeddings
- Additional columns to existing matches table for course matching
"""

from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector

# revision identifiers
revision = "003"
down_revision = "002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Reference courses table (curriculum metadata)
    op.create_table(
        "reference_courses",
        sa.Column("id", sa.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("program", sa.String(100), nullable=False, comment="e.g., Computer Science, Business"),
        sa.Column("department", sa.String(100), nullable=True),
        sa.Column("course_code", sa.String(50), nullable=True, comment="e.g., CS101, MATH201"),
        sa.Column("title", sa.String(500), nullable=False, comment="Course title for matching"),
        sa.Column("title_en", sa.String(500), nullable=True, comment="English translation if different"),
        sa.Column("title_fr", sa.String(500), nullable=True, comment="French translation if different"),
        sa.Column("description", sa.Text(), nullable=True, comment="Optional course description"),
        sa.Column("credits", sa.Float(), nullable=True),
        sa.Column("language", sa.String(10), nullable=False, server_default="en", comment="en or fr"),
        sa.Column("academic_year", sa.String(20), nullable=True, comment="e.g., 2025-2026"),
        sa.Column("semester", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        schema="app",
    )

    # Indexes for text search fallback
    op.create_index(
        "ix_reference_courses_title_trgm",
        "reference_courses",
        ["title"],
        schema="app",
        postgresql_using="gin",
        postgresql_ops={"title": "gin_trgm_ops"},
    )
    op.create_index(
        "ix_reference_courses_program",
        "reference_courses",
        ["program"],
        schema="app",
    )
    op.create_index(
        "ix_reference_courses_course_code",
        "reference_courses",
        ["course_code"],
        schema="app",
    )

    # Reference course embeddings (pgvector 384 dims for MiniLM)
    op.create_table(
        "reference_course_embeddings",
        sa.Column("id", sa.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("course_id", sa.UUID(), sa.ForeignKey("app.reference_courses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("embedding", Vector(384), nullable=False, comment="MiniLM-L12-v2 384-dim vector"),
        sa.Column("embedding_source", sa.String(50), nullable=False, server_default="title", comment="title, title_description, etc."),
        sa.Column("model_name", sa.String(100), nullable=False, comment="Model used for embedding"),
        sa.Column("model_version", sa.String(50), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        schema="app",
    )

    # IVFFlat index for fast similarity search (Section 10.2)
    op.execute("""
        CREATE INDEX ix_reference_course_embeddings_vector
        ON app.reference_course_embeddings
        USING ivfflat (embedding vector_cosine_ops)
        WITH (lists = 100);
    """)

    # Add matched_course_id FK to existing matches table (created in 001)
    op.add_column(
        "matches",
        sa.Column(
            "matched_course_id",
            sa.UUID(),
            sa.ForeignKey("app.reference_courses.id", ondelete="SET NULL"),
            nullable=True,
            comment="FK to reference_courses for semantic matching",
        ),
        schema="app",
    )

    # Add confidence score components (explainable scoring - Section 6.4)
    op.add_column(
        "matches",
        sa.Column("score_ocr", sa.Float(), nullable=True, comment="OCR quality score 0-100"),
        schema="app",
    )
    op.add_column(
        "matches",
        sa.Column("score_semantic", sa.Float(), nullable=True, comment="Cosine similarity score 0-100"),
        schema="app",
    )
    op.add_column(
        "matches",
        sa.Column("score_history", sa.Float(), nullable=True, comment="Historical accuracy boost 0-100"),
        schema="app",
    )

    # Add manual override FK
    op.add_column(
        "matches",
        sa.Column(
            "manual_override_course_id",
            sa.UUID(),
            sa.ForeignKey("app.reference_courses.id", ondelete="SET NULL"),
            nullable=True,
            comment="Admin manual course override",
        ),
        schema="app",
    )

    # Add verification tracking (is_verified instead of is_validated for consistency)
    op.add_column(
        "matches",
        sa.Column("is_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        schema="app",
    )
    op.add_column(
        "matches",
        sa.Column("verified_by", sa.String(100), nullable=True, comment="Keycloak user ID"),
        schema="app",
    )
    op.add_column(
        "matches",
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        schema="app",
    )

    # Create index for verification status
    op.create_index("ix_matches_is_verified", "matches", ["is_verified"], schema="app")


def downgrade() -> None:
    # Remove indexes
    op.drop_index("ix_matches_is_verified", table_name="matches", schema="app")

    # Remove added columns from matches
    op.drop_column("matches", "verified_at", schema="app")
    op.drop_column("matches", "verified_by", schema="app")
    op.drop_column("matches", "is_verified", schema="app")
    op.drop_column("matches", "manual_override_course_id", schema="app")
    op.drop_column("matches", "score_history", schema="app")
    op.drop_column("matches", "score_semantic", schema="app")
    op.drop_column("matches", "score_ocr", schema="app")
    op.drop_column("matches", "matched_course_id", schema="app")

    # Drop new tables
    op.drop_table("reference_course_embeddings", schema="app")
    op.drop_table("reference_courses", schema="app")
