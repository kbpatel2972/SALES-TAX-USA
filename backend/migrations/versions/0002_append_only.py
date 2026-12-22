"""Rule history and the audit log are append-only, enforced by the database.

Revision ID: 0002
Revises: 0001
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

FUNCTIONS = """
CREATE FUNCTION protect_state_rules() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN
    RAISE EXCEPTION 'Rule history cannot be deleted. Add a new version instead.';
  END IF;
  IF (NEW.state, NEW.category, NEW.key, NEW.value, NEW.version, NEW.effective_from, NEW.confidence, NEW.source_name, NEW.source_url,
      NEW.source_date, NEW.verified_on, NEW.notes, NEW.created_by, NEW.created_at)
     IS DISTINCT FROM
     (OLD.state, OLD.category, OLD.key, OLD.value, OLD.version, OLD.effective_from, OLD.confidence, OLD.source_name, OLD.source_url,
      OLD.source_date, OLD.verified_on, OLD.notes, OLD.created_by, OLD.created_at) THEN
    RAISE EXCEPTION 'A saved rule version cannot be changed. Add a new version instead.';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER state_rules_append_only BEFORE UPDATE OR DELETE ON state_rules FOR EACH ROW EXECUTE FUNCTION protect_state_rules();

CREATE FUNCTION protect_audit_log() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'The activity log cannot be changed.';
END $$;
CREATE TRIGGER audit_log_append_only BEFORE UPDATE OR DELETE ON audit_log FOR EACH ROW EXECUTE FUNCTION protect_audit_log();
"""


def upgrade() -> None:
    op.execute(FUNCTIONS)


def downgrade() -> None:
    op.execute("DROP TRIGGER audit_log_append_only ON audit_log; DROP FUNCTION protect_audit_log();"
               "DROP TRIGGER state_rules_append_only ON state_rules; DROP FUNCTION protect_state_rules();")
