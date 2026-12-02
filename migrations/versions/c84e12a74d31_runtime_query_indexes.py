"""Add indexes for worker scheduling and management history queries."""

from alembic import op

revision = "c84e12a74d31"
down_revision = "b71ca9d2f4e0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_operations_worker_schedule",
        "operations",
        ["state", "next_poll", "lease_until"],
        unique=False,
    )
    op.create_index(
        "ix_operations_created_at",
        "operations",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        "ix_device_commands_state_expires_at",
        "device_commands",
        ["state", "expires_at"],
        unique=False,
    )
    op.create_index(
        "ix_device_observations_device_observed_at",
        "device_observations",
        ["device_id", "observed_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_device_observations_device_observed_at", table_name="device_observations")
    op.drop_index("ix_device_commands_state_expires_at", table_name="device_commands")
    op.drop_index("ix_operations_created_at", table_name="operations")
    op.drop_index("ix_operations_worker_schedule", table_name="operations")
