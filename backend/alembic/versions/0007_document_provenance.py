from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "documents",
        sa.Column(
            "provenance",
            sa.String(30),
            nullable=False,
            server_default="user_submitted",
        ),
    )
    # Mark the known synthetic test upload in this isolated Phase 5 database.
    op.execute(
        "UPDATE documents SET provenance = 'synthetic_test' "
        "WHERE id = 'a44c7481-473d-463e-99d4-def4169e385c'"
    )


def downgrade():
    op.drop_column("documents", "provenance")
