"""Initial schema with all tables

Revision ID: 001
Revises:
Create Date: 2024-01-27

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Ensure app schema exists
    op.execute("CREATE SCHEMA IF NOT EXISTS app")

    # Ensure extensions are enabled
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE EXTENSION IF NOT EXISTS \"uuid-ossp\"")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    # Create enum types
    op.execute("""
        DO $$ BEGIN
            CREATE TYPE app.document_status AS ENUM (
                'uploaded', 'queued', 'processing', 'needs_review',
                'approved', 'rejected', 'failed', 'unprocessable'
            );
        EXCEPTION
            WHEN duplicate_object THEN null;
        END $$;
    """)

    op.execute("""
        DO $$ BEGIN
            CREATE TYPE app.job_status AS ENUM (
                'pending', 'running', 'completed', 'failed', 'cancelled'
            );
        EXCEPTION
            WHEN duplicate_object THEN null;
        END $$;
    """)

    op.execute("""
        DO $$ BEGIN
            CREATE TYPE app.job_type AS ENUM (
                'ocr', 'embedding', 'matching', 'full_pipeline'
            );
        EXCEPTION
            WHEN duplicate_object THEN null;
        END $$;
    """)

    op.execute("""
        DO $$ BEGIN
            CREATE TYPE app.confidence_tier AS ENUM ('high', 'medium', 'low');
        EXCEPTION
            WHEN duplicate_object THEN null;
        END $$;
    """)

    op.execute("""
        DO $$ BEGIN
            CREATE TYPE app.validation_action AS ENUM (
                'approve', 'reject', 'correct', 'escalate', 'comment'
            );
        EXCEPTION
            WHEN duplicate_object THEN null;
        END $$;
    """)

    # Create documents table
    op.create_table(
        "documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("uuid_generate_v4()")),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("file_size", sa.Integer, nullable=False),
        sa.Column("storage_bucket", sa.String(100), nullable=False),
        sa.Column("storage_key", sa.String(500), nullable=False),
        sa.Column("status", sa.Enum("uploaded", "queued", "processing", "needs_review",
                                     "approved", "rejected", "failed", "unprocessable",
                                     name="document_status", schema="app"),
                  nullable=False, server_default="uploaded"),
        sa.Column("created_by", sa.String(100), nullable=False),
        sa.Column("assigned_to", sa.String(100), nullable=True),
        sa.Column("page_count", sa.Integer, nullable=True),
        sa.Column("language", sa.String(10), nullable=True),
        sa.Column("document_type", sa.String(50), nullable=True),
        sa.Column("overall_confidence", sa.Float, nullable=True),
        sa.Column("confidence_tier", sa.Enum("high", "medium", "low",
                                              name="confidence_tier", schema="app"),
                  nullable=True),
        sa.Column("error_message", sa.Text, nullable=True),
        sa.Column("error_code", sa.String(50), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  server_default=sa.text("now()"), nullable=False),
        schema="app",
    )
    op.create_index("ix_documents_status", "documents", ["status"], schema="app")
    op.create_index("ix_documents_created_by", "documents", ["created_by"], schema="app")
    op.create_index("ix_documents_confidence_tier", "documents", ["confidence_tier"], schema="app")

    # Create document_pages table
    op.create_table(
        "document_pages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("uuid_generate_v4()")),
        sa.Column("document_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("app.documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("page_number", sa.Integer, nullable=False),
        sa.Column("image_bucket", sa.String(100), nullable=False),
        sa.Column("image_key", sa.String(500), nullable=False),
        sa.Column("ocr_text", sa.Text, nullable=True),
        sa.Column("ocr_confidence", sa.Float, nullable=True),
        sa.Column("ocr_layout", postgresql.JSONB, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  server_default=sa.text("now()"), nullable=False),
        schema="app",
    )
    op.create_index("ix_document_pages_doc_page", "document_pages",
                    ["document_id", "page_number"], schema="app")

    # Create extractions table
    op.create_table(
        "extractions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("uuid_generate_v4()")),
        sa.Column("document_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("app.documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("field_type", sa.String(50), nullable=False),
        sa.Column("field_value", sa.Text, nullable=False),
        sa.Column("normalized_value", sa.Text, nullable=True),
        sa.Column("page_number", sa.Integer, nullable=True),
        sa.Column("bounding_box", postgresql.JSONB, nullable=True),
        sa.Column("ocr_confidence", sa.Float, nullable=False),
        sa.Column("subject_name", sa.String(255), nullable=True),
        sa.Column("grade_value", sa.String(20), nullable=True),
        sa.Column("credits", sa.Float, nullable=True),
        sa.Column("embedding", sa.Column("embedding", sa.LargeBinary), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  server_default=sa.text("now()"), nullable=False),
        schema="app",
    )
    op.create_index("ix_extractions_document_id", "extractions", ["document_id"], schema="app")

    # Add vector column separately (Alembic doesn't handle custom types well)
    op.execute("ALTER TABLE app.extractions DROP COLUMN IF EXISTS embedding")
    op.execute("ALTER TABLE app.extractions ADD COLUMN embedding vector(384)")

    # Create matches table
    op.create_table(
        "matches",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("uuid_generate_v4()")),
        sa.Column("document_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("app.documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("extraction_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("app.extractions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("match_type", sa.String(50), nullable=False),
        sa.Column("source_value", sa.Text, nullable=False),
        sa.Column("matched_reference_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("matched_value", sa.Text, nullable=True),
        sa.Column("similarity_score", sa.Float, nullable=False),
        sa.Column("combined_confidence", sa.Float, nullable=False),
        sa.Column("confidence_tier", sa.Enum("high", "medium", "low",
                                              name="confidence_tier", schema="app",
                                              create_type=False), nullable=False),
        sa.Column("alternatives", postgresql.JSONB, nullable=True),
        sa.Column("is_validated", sa.Boolean, default=False, nullable=False),
        sa.Column("validated_by", sa.String(100), nullable=True),
        sa.Column("validated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("validation_notes", sa.Text, nullable=True),
        sa.Column("was_corrected", sa.Boolean, default=False, nullable=False),
        sa.Column("corrected_value", sa.Text, nullable=True),
        sa.Column("corrected_reference_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  server_default=sa.text("now()"), nullable=False),
        schema="app",
    )
    op.create_index("ix_matches_document_id", "matches", ["document_id"], schema="app")
    op.create_index("ix_matches_confidence_tier", "matches", ["confidence_tier"], schema="app")

    # Create processing_jobs table
    op.create_table(
        "processing_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("uuid_generate_v4()")),
        sa.Column("document_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("app.documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_type", sa.Enum("ocr", "embedding", "matching", "full_pipeline",
                                       name="job_type", schema="app"), nullable=False),
        sa.Column("status", sa.Enum("pending", "running", "completed", "failed", "cancelled",
                                     name="job_status", schema="app"),
                  nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer, default=0, nullable=False),
        sa.Column("max_retries", sa.Integer, default=3, nullable=False),
        sa.Column("queued_at", sa.DateTime(timezone=True),
                  server_default=sa.text("now()"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("result", postgresql.JSONB, nullable=True),
        sa.Column("error_message", sa.Text, nullable=True),
        sa.Column("error_traceback", sa.Text, nullable=True),
        sa.Column("worker_id", sa.String(100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  server_default=sa.text("now()"), nullable=False),
        schema="app",
    )
    op.create_index("ix_processing_jobs_document_id", "processing_jobs",
                    ["document_id"], schema="app")
    op.create_index("ix_processing_jobs_status", "processing_jobs", ["status"], schema="app")

    # Create validation_events table (immutable audit trail)
    op.create_table(
        "validation_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("uuid_generate_v4()")),
        sa.Column("document_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("app.documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("match_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("app.matches.id", ondelete="SET NULL"), nullable=True),
        sa.Column("user_id", sa.String(100), nullable=False),
        sa.Column("user_email", sa.String(255), nullable=True),
        sa.Column("user_roles", postgresql.ARRAY(sa.String), nullable=True),
        sa.Column("action", sa.Enum("approve", "reject", "correct", "escalate", "comment",
                                     name="validation_action", schema="app"), nullable=False),
        sa.Column("field_name", sa.String(100), nullable=True),
        sa.Column("before_value", sa.Text, nullable=True),
        sa.Column("after_value", sa.Text, nullable=True),
        sa.Column("notes", sa.Text, nullable=True),
        sa.Column("metadata", postgresql.JSONB, nullable=True),
        sa.Column("ip_address", sa.String(45), nullable=True),
        sa.Column("user_agent", sa.String(500), nullable=True),
        sa.Column("trace_id", sa.String(100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  server_default=sa.text("now()"), nullable=False),
        schema="app",
    )
    op.create_index("ix_validation_events_document_id", "validation_events",
                    ["document_id"], schema="app")
    op.create_index("ix_validation_events_user_id", "validation_events",
                    ["user_id"], schema="app")
    op.create_index("ix_validation_events_created", "validation_events",
                    ["created_at"], schema="app")

    # Create system_config table
    op.create_table(
        "system_config",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("uuid_generate_v4()")),
        sa.Column("config_key", sa.String(100), unique=True, nullable=False),
        sa.Column("config_value", sa.Text, nullable=False),
        sa.Column("value_type", sa.String(20), default="string", nullable=False),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("modified_by", sa.String(100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  server_default=sa.text("now()"), nullable=False),
        schema="app",
    )
    op.create_index("ix_system_config_key", "system_config", ["config_key"], schema="app")

    # Insert default configuration values
    op.execute("""
        INSERT INTO app.system_config (config_key, config_value, value_type, description)
        VALUES
            ('high_confidence_threshold', '85', 'integer', 'High confidence threshold percentage'),
            ('medium_confidence_threshold', '60', 'integer', 'Medium confidence threshold percentage'),
            ('audit_sample_rate', '5', 'integer', 'Percentage of requests to sample for audit')
        ON CONFLICT (config_key) DO NOTHING
    """)

    # Create correction_memory table
    op.create_table(
        "correction_memory",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("uuid_generate_v4()")),
        sa.Column("field_type", sa.String(50), nullable=False),
        sa.Column("original_value", sa.Text, nullable=False),
        sa.Column("corrected_value", sa.Text, nullable=False),
        sa.Column("reference_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("document_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("app.documents.id", ondelete="SET NULL"), nullable=True),
        sa.Column("usage_count", sa.Integer, default=1, nullable=False),
        sa.Column("corrected_by", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  server_default=sa.text("now()"), nullable=False),
        schema="app",
    )
    op.create_index("ix_correction_memory_field_type", "correction_memory",
                    ["field_type"], schema="app")

    # Add vector columns for correction_memory
    op.execute("ALTER TABLE app.correction_memory ADD COLUMN IF NOT EXISTS original_embedding vector(384)")
    op.execute("ALTER TABLE app.correction_memory ADD COLUMN IF NOT EXISTS corrected_embedding vector(384)")

    # Create vector indexes for similarity search
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_extractions_embedding
        ON app.extractions USING ivfflat (embedding vector_cosine_ops)
        WITH (lists = 100)
    """)

    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_correction_memory_original_embedding
        ON app.correction_memory USING ivfflat (original_embedding vector_cosine_ops)
        WITH (lists = 100)
    """)


def downgrade() -> None:
    op.drop_table("correction_memory", schema="app")
    op.drop_table("system_config", schema="app")
    op.drop_table("validation_events", schema="app")
    op.drop_table("processing_jobs", schema="app")
    op.drop_table("matches", schema="app")
    op.drop_table("extractions", schema="app")
    op.drop_table("document_pages", schema="app")
    op.drop_table("documents", schema="app")

    op.execute("DROP TYPE IF EXISTS app.validation_action")
    op.execute("DROP TYPE IF EXISTS app.confidence_tier")
    op.execute("DROP TYPE IF EXISTS app.job_type")
    op.execute("DROP TYPE IF EXISTS app.job_status")
    op.execute("DROP TYPE IF EXISTS app.document_status")
