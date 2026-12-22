"""Official local rate files: loads, ZIP boundaries and grocery rates.

Revision ID: 0003
Revises: 0002
"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("rate_files", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("state", sa.String(2), nullable=False), sa.Column("name", sa.String(300), nullable=False),
                    sa.Column("url", sa.Text(), nullable=False), sa.Column("rates", sa.Integer(), nullable=False), sa.Column("ranges", sa.Integer(), nullable=False),
                    sa.Column("loaded_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_rate_files_state", "rate_files", ["state"])
    op.create_table("rate_areas", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("state", sa.String(2), nullable=False), sa.Column("zip", sa.String(5), nullable=False),
                    sa.Column("source", sa.String(1), nullable=False), sa.Column("low", sa.Integer(), nullable=False), sa.Column("high", sa.Integer(), nullable=False),
                    sa.Column("parts", sa.Text(), nullable=False), sa.Column("effective_from", sa.Date(), nullable=False), sa.Column("effective_to", sa.Date()))
    op.create_index("ix_area_zip", "rate_areas", ["state", "zip"])
    op.add_column("local_rates", sa.Column("county", sa.String(120)))
    op.add_column("local_rates", sa.Column("area", sa.String(200)))
    op.add_column("local_rates", sa.Column("food_rate", sa.Numeric(8, 6)))
    op.add_column("local_rates", sa.Column("file_id", sa.Integer(), sa.ForeignKey("rate_files.id")))
    op.create_index("ix_local_code", "local_rates", ["state", "code"])


def downgrade() -> None:
    op.drop_index("ix_local_code", "local_rates")
    for c in ("file_id", "food_rate", "area", "county"):
        op.drop_column("local_rates", c)
    op.drop_table("rate_areas")
    op.drop_table("rate_files")
