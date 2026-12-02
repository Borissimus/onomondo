"""Add indexes used by periodic retention cleanup."""

from alembic import op

revision = "b71ca9d2f4e0"
down_revision = "6902ecf52a58"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_device_observations_observed_at",
        "device_observations",
        ["observed_at"],
        unique=False,
    )
    op.create_index(
        "ix_outbox_delivered_created_at",
        "outbox",
        ["delivered", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_outbox_delivered_created_at", table_name="outbox")
    op.drop_index("ix_device_observations_observed_at", table_name="device_observations")
