from alembic import op
import sqlalchemy as sa

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade():
    # Extend the existing organisation table.
    op.add_column(
        "organisation",
        sa.Column("slug", sa.String(100), nullable=True),
    )
    op.add_column(
        "organisation",
        sa.Column(
            "status",
            sa.String(20),
            nullable=False,
            server_default="active",
        ),
    )
    op.add_column(
        "organisation",
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )

    # Add a platform-level privilege independently of organisation roles.
    op.add_column(
        "users",
        sa.Column(
            "is_platform_admin",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )

    # Create the initial workspace without deleting existing records.
    op.execute("""
        INSERT INTO organisation (id, name, jurisdiction, slug, status)
        VALUES (
            1,
            'EcoAudit Legacy Workspace',
            '',
            'legacy-workspace',
            'active'
        )
        ON CONFLICT (id) DO NOTHING
    """)

    # Give any pre-existing organisation records a safe unique slug.
    op.execute("""
        UPDATE organisation
        SET slug = CASE
            WHEN id = 1 THEN 'legacy-workspace'
            ELSE 'organisation-' || id::text
        END
        WHERE slug IS NULL
    """)

    op.alter_column(
        "organisation",
        "slug",
        existing_type=sa.String(100),
        nullable=False,
    )

    op.create_index(
        "ix_organisation_slug",
        "organisation",
        ["slug"],
        unique=True,
    )

    # User-to-organisation relationship.
    op.create_table(
        "organisation_memberships",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "organisation_id",
            sa.Integer(),
            sa.ForeignKey("organisation.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(30), nullable=False),
        sa.Column(
            "status",
            sa.String(20),
            nullable=False,
            server_default="active",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "user_id",
            "organisation_id",
            name="uq_membership_user_organisation",
        ),
    )

    op.create_index(
        "ix_organisation_memberships_user_id",
        "organisation_memberships",
        ["user_id"],
    )
    op.create_index(
        "ix_organisation_memberships_organisation_id",
        "organisation_memberships",
        ["organisation_id"],
    )

    # Secure invitation records. Only token hashes are stored.
    op.create_table(
        "organisation_invitations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "organisation_id",
            sa.Integer(),
            sa.ForeignKey("organisation.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("role", sa.String(30), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column(
            "invited_by",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "expires_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column(
            "accepted_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "revoked_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.UniqueConstraint(
            "token_hash",
            name="uq_organisation_invitation_token_hash",
        ),
    )

    op.create_index(
        "ix_organisation_invitations_organisation_id",
        "organisation_invitations",
        ["organisation_id"],
    )
    op.create_index(
        "ix_organisation_invitations_email",
        "organisation_invitations",
        ["email"],
    )

    # Preserve the existing reviewer role while granting workspace
    # administration through a separate membership permission.
    op.execute("""
        INSERT INTO organisation_memberships
            (user_id, organisation_id, role, status)
        SELECT id, 1, 'organisation_admin', 'active'
        FROM users
        WHERE id = 1
        ON CONFLICT (user_id, organisation_id) DO NOTHING
    """)

    # Keep the serial sequence correct after explicitly inserting ID 1.
    op.execute("""
        SELECT setval(
            pg_get_serial_sequence('organisation', 'id'),
            GREATEST(COALESCE((SELECT MAX(id) FROM organisation), 1), 1),
            true
        )
    """)


def downgrade():
    op.drop_index(
        "ix_organisation_invitations_email",
        table_name="organisation_invitations",
    )
    op.drop_index(
        "ix_organisation_invitations_organisation_id",
        table_name="organisation_invitations",
    )
    op.drop_table("organisation_invitations")

    op.drop_index(
        "ix_organisation_memberships_organisation_id",
        table_name="organisation_memberships",
    )
    op.drop_index(
        "ix_organisation_memberships_user_id",
        table_name="organisation_memberships",
    )
    op.drop_table("organisation_memberships")

    op.drop_index("ix_organisation_slug", table_name="organisation")
    op.drop_column("users", "is_platform_admin")
    op.drop_column("organisation", "created_at")
    op.drop_column("organisation", "status")
    op.drop_column("organisation", "slug")
