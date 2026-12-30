from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"

def upgrade():
    C, s, now = sa.Column, sa.String, sa.func.now()
    op.create_table("audit_runs",
        C("id", s(36), primary_key=True), C("owner_id", s(36), nullable=False),
        C("objective", sa.Text, nullable=False), C("jurisdiction", s(100), nullable=False),
        C("status", s(30), nullable=False), C("result", sa.JSON, nullable=False),
        C("error", sa.Text, nullable=False), C("created_at", sa.DateTime, server_default=now, nullable=False))
    op.create_index("ix_audit_runs_owner_id", "audit_runs", ["owner_id"])
    op.create_table("agent_executions",
        C("id", sa.Integer, primary_key=True),
        C("audit_id", s(36), sa.ForeignKey("audit_runs.id"), nullable=False),
        C("agent", s(40), nullable=False), C("status", s(20), nullable=False),
        C("output", sa.JSON, nullable=False), C("error", sa.Text, nullable=False),
        C("started_at", sa.DateTime, server_default=now, nullable=False), C("finished_at", sa.DateTime))
    op.create_index("ix_agent_executions_audit_id", "agent_executions", ["audit_id"])

def downgrade():
    op.drop_table("agent_executions")
    op.drop_table("audit_runs")
