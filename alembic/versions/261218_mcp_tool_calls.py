"""Count MCP tool calls per tool and day, and each user's last call.

Revision ID: 261218_mcp_tool_calls
Revises: 261130_release_record
Create Date: 2026-12-18

The admin dashboard reports MCP use (docs/administration.md, MCP use). The
table holds counts only; ``users.last_mcp_call_at`` is NULL for everyone until
their first call after this revision.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "261218_mcp_tool_calls"
down_revision: str | None = "261130_release_record"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "mcp_tool_calls",
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("tool", sa.String(length=100), nullable=False),
        sa.Column("calls", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("day", "tool"),
    )
    op.add_column("users", sa.Column("last_mcp_call_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "last_mcp_call_at")
    op.drop_table("mcp_tool_calls")
