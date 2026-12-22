"""Varias cuentas de Facebook y TikTok por funcionario

Revision ID: 0011_multiple_social_accounts
Revises: 0010_publication_meta_comments
Create Date: 2026-12-22 12:00:00.000000

Solo agrega o relaja: retira la restricción de una cuenta por plataforma y añade a cada
interacción la cuenta con la que se hizo. No modifica ni elimina cuentas ni interacciones.
El arranque de la aplicación aplica lo mismo, por eso cada paso comprueba si ya está hecho.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = '0011_multiple_social_accounts'
down_revision: Union[str, None] = '0010_publication_meta_comments'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE social_accounts DROP CONSTRAINT IF EXISTS uq_employee_platform_account")
        op.execute(
            "ALTER TABLE interactions ADD COLUMN IF NOT EXISTS social_account_id UUID "
            "REFERENCES social_accounts(id) ON DELETE SET NULL"
        )
    else:
        with op.batch_alter_table("social_accounts") as batch_op:
            batch_op.drop_constraint("uq_employee_platform_account", type_="unique")
        op.add_column("interactions", sa.Column("social_account_id", sa.Uuid(), nullable=True))
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_interactions_social_account_id ON interactions (social_account_id)"
    )


def downgrade() -> None:
    # La restricción anterior no se repone: fallaría, o exigiría borrar cuentas, si algún
    # funcionario ya tiene varias. El código anterior funciona sin ella.
    op.drop_index("ix_interactions_social_account_id", table_name="interactions")
    op.drop_column("interactions", "social_account_id")
