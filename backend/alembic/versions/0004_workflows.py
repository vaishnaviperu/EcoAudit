from alembic import op
from app.db.models import Base

revision = "0004"
down_revision = "0003"
NAMES = ["users", "login_sessions", "workflow_items", "approval_events"]

def upgrade():
    Base.metadata.create_all(op.get_bind(), tables=[Base.metadata.tables[n] for n in NAMES])
    if op.get_bind().dialect.name == "postgresql":
        op.execute("""CREATE FUNCTION block_history_change() RETURNS trigger LANGUAGE plpgsql AS
            $$ BEGIN RAISE EXCEPTION 'approval history is immutable'; END $$""")
        op.execute("""CREATE TRIGGER approval_events_locked BEFORE UPDATE OR DELETE ON approval_events
            FOR EACH ROW EXECUTE FUNCTION block_history_change()""")
    else:
        for verb in ("UPDATE", "DELETE"):
            op.execute(f"CREATE TRIGGER lock_{verb.lower()} BEFORE {verb} ON approval_events "
                       "BEGIN SELECT RAISE(ABORT, 'approval history is immutable'); END")

def downgrade():
    for name in reversed(NAMES):
        op.drop_table(name)
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP FUNCTION block_history_change()")
