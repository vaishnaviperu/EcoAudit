from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"

def upgrade():
    C, s = sa.Column, sa.String
    op.add_column("documents", C("effective_date", s(10), nullable=False, server_default=""))
    op.create_table("compliance_findings",
        C("id", sa.Integer, primary_key=True),
        C("audit_id", s(36), sa.ForeignKey("audit_runs.id"), nullable=False),
        C("ref", s(10), nullable=False), C("domain", s(20), nullable=False), C("status", s(30), nullable=False),
        C("requirement", sa.Text, nullable=False), C("explanation", sa.Text, nullable=False),
        C("missing", sa.JSON, nullable=False), C("source", sa.JSON, nullable=False),
        C("evidence", sa.JSON, nullable=False))
    for col in ("audit_id", "domain"):
        op.create_index(f"ix_compliance_findings_{col}", "compliance_findings", [col])
    op.create_table("risk_assessments",
        C("id", sa.Integer, primary_key=True),
        C("finding_id", sa.Integer, sa.ForeignKey("compliance_findings.id"), nullable=False),
        C("origin", s(10), nullable=False), C("factors", sa.JSON, nullable=False), C("score", sa.Double),
        C("level", s(15), nullable=False), C("rationale", sa.Text, nullable=False),
        C("created_at", sa.DateTime, server_default=sa.func.now(), nullable=False))
    op.create_index("ix_risk_assessments_finding_id", "risk_assessments", ["finding_id"])

def downgrade():
    op.drop_table("risk_assessments")
    op.drop_table("compliance_findings")
    op.drop_column("documents", "effective_date")
