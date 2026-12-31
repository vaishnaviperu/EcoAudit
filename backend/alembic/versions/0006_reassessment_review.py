from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "finding_reassessments",
        sa.Column(
            "review_status",
            sa.String(20),
            nullable=False,
            server_default="pending",
        ),
    )

    op.add_column(
        "finding_reassessments",
        sa.Column(
            "decided_by",
            sa.String(80),
            nullable=True,
        ),
    )

    op.add_column(
        "finding_reassessments",
        sa.Column(
            "decision_comment",
            sa.Text(),
            nullable=False,
            server_default="",
        ),
    )


def downgrade():
    op.drop_column("finding_reassessments", "decision_comment")
    op.drop_column("finding_reassessments", "decided_by")
    op.drop_column("finding_reassessments", "review_status")
