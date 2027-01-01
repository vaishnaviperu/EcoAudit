"""Add organisation ownership to existing tenant data."""

from alembic import op
import sqlalchemy as sa


revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


TABLES = (
    "documents",
    "audit_runs",
    "agent_executions",
    "compliance_findings",
    "risk_assessments",
    "workflow_items",
    "finding_reassessments",
    "approval_events",
)


def upgrade():
    connection = op.get_bind()

    organisation_exists = connection.execute(
        sa.text("SELECT id FROM organisation WHERE id = 1")
    ).first()

    if organisation_exists is None:
        raise RuntimeError(
            "Legacy organisation ID 1 is missing; refusing tenant migration."
        )

    for table in TABLES:
        op.add_column(
            table,
            sa.Column("organisation_id", sa.Integer(), nullable=True),
        )

        if table == "approval_events":
            op.execute("ALTER TABLE approval_events DISABLE TRIGGER approval_events_locked")

        op.execute(
            sa.text(
                f"UPDATE {table} "
                "SET organisation_id = 1 "
                "WHERE organisation_id IS NULL"
            )
        )

        if table == "approval_events":
            op.execute("ALTER TABLE approval_events ENABLE TRIGGER approval_events_locked")

        remaining = connection.execute(
            sa.text(
                f"SELECT COUNT(*) FROM {table} "
                "WHERE organisation_id IS NULL"
            )
        ).scalar_one()

        if remaining:
            raise RuntimeError(
                f"Tenant backfill failed for {table}: {remaining} null rows."
            )

        op.alter_column(
            table,
            "organisation_id",
            existing_type=sa.Integer(),
            nullable=False,
        )

        op.create_foreign_key(
            f"fk_{table}_organisation_id",
            table,
            "organisation",
            ["organisation_id"],
            ["id"],
            ondelete="RESTRICT",
        )

        op.create_index(
            f"ix_{table}_organisation_id",
            table,
            ["organisation_id"],
        )


def downgrade():
    for table in reversed(TABLES):
        op.drop_index(
            f"ix_{table}_organisation_id",
            table_name=table,
        )

        op.drop_constraint(
            f"fk_{table}_organisation_id",
            table,
            type_="foreignkey",
        )

        op.drop_column(table, "organisation_id")
