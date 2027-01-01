from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"

def upgrade():
    op.create_table("organisation", sa.Column("id", sa.Integer, primary_key=True),
                    sa.Column("name", sa.String(200), nullable=False),
                    sa.Column("jurisdiction", sa.String(100), nullable=False))

def downgrade():
    op.drop_table("organisation")
