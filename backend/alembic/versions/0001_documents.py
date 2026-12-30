from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None

def upgrade():
    s = sa.String
    op.create_table("documents",
        sa.Column("id", s(36), primary_key=True),
        sa.Column("owner_id", s(36), nullable=False),
        sa.Column("filename", s(255), nullable=False),
        sa.Column("sha256", s(64), nullable=False),
        sa.Column("category", s(30), nullable=False),
        sa.Column("jurisdiction", s(100), nullable=False),
        sa.Column("version", s(50), nullable=False),
        sa.Column("status", s(20), nullable=False),
        sa.Column("chunks", sa.Integer, nullable=False),
        sa.Column("error", sa.Text, nullable=False),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("owner_id", "sha256"))
    op.create_index("ix_documents_owner_id", "documents", ["owner_id"])

def downgrade():
    op.drop_table("documents")
