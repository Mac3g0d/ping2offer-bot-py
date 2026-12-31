"""Схема версии на Node.js

Для чистой базы создаёт таблицы, для базы прежнего бота ничего не меняет.

Revision ID: 0001
Revises:
"""

from alembic import op

from ping2offer.migrations.legacy import DDL, TABLES

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    for statement in DDL:
        op.execute(statement)


def downgrade() -> None:
    for table in reversed(TABLES):
        op.drop_table(table)
