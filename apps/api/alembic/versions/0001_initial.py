"""Initial schema, full-text search, and row level security.

Revision ID: 0001_initial
Revises:
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from resolvedesk.models import Base

revision: str = "0001_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

RLS_SQL = """
CREATE OR REPLACE FUNCTION app_is_staff() RETURNS boolean
LANGUAGE sql STABLE AS $$
  SELECT current_setting('app.role', true) IN ('agent', 'supervisor', 'service')
$$;

CREATE OR REPLACE FUNCTION policy_search_update() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  NEW.search := to_tsvector(
    'english', coalesce(NEW.title, '') || ' ' || coalesce(NEW.body, '')
  );
  RETURN NEW;
END
$$;

DROP TRIGGER IF EXISTS policy_search_trg ON policy_documents;
CREATE TRIGGER policy_search_trg
BEFORE INSERT OR UPDATE ON policy_documents
FOR EACH ROW EXECUTE FUNCTION policy_search_update();

ALTER TABLE customers ENABLE ROW LEVEL SECURITY;
ALTER TABLE customers FORCE ROW LEVEL SECURITY;
ALTER TABLE orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE orders FORCE ROW LEVEL SECURITY;
ALTER TABLE shipments ENABLE ROW LEVEL SECURITY;
ALTER TABLE shipments FORCE ROW LEVEL SECURITY;
ALTER TABLE payments ENABLE ROW LEVEL SECURITY;
ALTER TABLE payments FORCE ROW LEVEL SECURITY;
ALTER TABLE refunds ENABLE ROW LEVEL SECURITY;
ALTER TABLE refunds FORCE ROW LEVEL SECURITY;
ALTER TABLE tickets ENABLE ROW LEVEL SECURITY;
ALTER TABLE tickets FORCE ROW LEVEL SECURITY;
ALTER TABLE messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE messages FORCE ROW LEVEL SECURITY;
ALTER TABLE agent_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE agent_runs FORCE ROW LEVEL SECURITY;
ALTER TABLE run_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE run_events FORCE ROW LEVEL SECURITY;
ALTER TABLE approvals ENABLE ROW LEVEL SECURITY;
ALTER TABLE approvals FORCE ROW LEVEL SECURITY;
ALTER TABLE actions ENABLE ROW LEVEL SECURITY;
ALTER TABLE actions FORCE ROW LEVEL SECURITY;
ALTER TABLE eval_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE eval_runs FORCE ROW LEVEL SECURITY;
ALTER TABLE eval_results ENABLE ROW LEVEL SECURITY;
ALTER TABLE eval_results FORCE ROW LEVEL SECURITY;
ALTER TABLE policy_documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE policy_documents FORCE ROW LEVEL SECURITY;

CREATE POLICY customers_select ON customers FOR SELECT
  USING (app_is_staff() OR id = current_setting('app.customer_id', true));
CREATE POLICY customers_write ON customers FOR ALL
  USING (app_is_staff()) WITH CHECK (app_is_staff());

CREATE POLICY orders_all ON orders FOR ALL
  USING (app_is_staff() OR customer_id = current_setting('app.customer_id', true))
  WITH CHECK (app_is_staff() OR customer_id = current_setting('app.customer_id', true));

CREATE POLICY shipments_all ON shipments FOR ALL
  USING (
    app_is_staff() OR EXISTS (
      SELECT 1 FROM orders o
      WHERE o.id = shipments.order_id
        AND o.customer_id = current_setting('app.customer_id', true)
    )
  )
  WITH CHECK (
    app_is_staff() OR EXISTS (
      SELECT 1 FROM orders o
      WHERE o.id = shipments.order_id
        AND o.customer_id = current_setting('app.customer_id', true)
    )
  );

CREATE POLICY payments_all ON payments FOR ALL
  USING (
    app_is_staff() OR EXISTS (
      SELECT 1 FROM orders o
      WHERE o.id = payments.order_id
        AND o.customer_id = current_setting('app.customer_id', true)
    )
  )
  WITH CHECK (
    app_is_staff() OR EXISTS (
      SELECT 1 FROM orders o
      WHERE o.id = payments.order_id
        AND o.customer_id = current_setting('app.customer_id', true)
    )
  );

CREATE POLICY refunds_all ON refunds FOR ALL
  USING (
    app_is_staff() OR EXISTS (
      SELECT 1 FROM orders o
      WHERE o.id = refunds.order_id
        AND o.customer_id = current_setting('app.customer_id', true)
    )
  )
  WITH CHECK (
    app_is_staff() OR EXISTS (
      SELECT 1 FROM orders o
      WHERE o.id = refunds.order_id
        AND o.customer_id = current_setting('app.customer_id', true)
    )
  );

CREATE POLICY tickets_all ON tickets FOR ALL
  USING (app_is_staff() OR customer_id = current_setting('app.customer_id', true))
  WITH CHECK (app_is_staff() OR customer_id = current_setting('app.customer_id', true));

CREATE POLICY messages_all ON messages FOR ALL
  USING (
    app_is_staff() OR EXISTS (
      SELECT 1 FROM tickets t
      WHERE t.id = messages.ticket_id
        AND t.customer_id = current_setting('app.customer_id', true)
    )
  )
  WITH CHECK (
    app_is_staff() OR EXISTS (
      SELECT 1 FROM tickets t
      WHERE t.id = messages.ticket_id
        AND t.customer_id = current_setting('app.customer_id', true)
    )
  );

CREATE POLICY agent_runs_all ON agent_runs FOR ALL
  USING (app_is_staff() OR customer_id = current_setting('app.customer_id', true))
  WITH CHECK (app_is_staff() OR customer_id = current_setting('app.customer_id', true));

CREATE POLICY run_events_all ON run_events FOR ALL
  USING (
    app_is_staff() OR EXISTS (
      SELECT 1 FROM agent_runs r
      WHERE r.id = run_events.run_id
        AND r.customer_id = current_setting('app.customer_id', true)
    )
  )
  WITH CHECK (
    app_is_staff() OR EXISTS (
      SELECT 1 FROM agent_runs r
      WHERE r.id = run_events.run_id
        AND r.customer_id = current_setting('app.customer_id', true)
    )
  );

CREATE POLICY approvals_read ON approvals FOR SELECT
  USING (
    app_is_staff() OR EXISTS (
      SELECT 1 FROM agent_runs r
      WHERE r.id = approvals.run_id
        AND r.customer_id = current_setting('app.customer_id', true)
    )
  );
CREATE POLICY approvals_write ON approvals FOR INSERT
  WITH CHECK (app_is_staff());
CREATE POLICY approvals_update ON approvals FOR UPDATE
  USING (app_is_staff()) WITH CHECK (app_is_staff());
CREATE POLICY approvals_delete ON approvals FOR DELETE
  USING (app_is_staff());

CREATE POLICY actions_all ON actions FOR ALL
  USING (
    app_is_staff() OR EXISTS (
      SELECT 1 FROM agent_runs r
      WHERE r.id = actions.run_id
        AND r.customer_id = current_setting('app.customer_id', true)
    )
  )
  WITH CHECK (
    app_is_staff() OR EXISTS (
      SELECT 1 FROM agent_runs r
      WHERE r.id = actions.run_id
        AND r.customer_id = current_setting('app.customer_id', true)
    )
  );

CREATE POLICY eval_runs_all ON eval_runs FOR ALL
  USING (app_is_staff()) WITH CHECK (app_is_staff());
CREATE POLICY eval_results_all ON eval_results FOR ALL
  USING (app_is_staff()) WITH CHECK (app_is_staff());

CREATE POLICY policy_read ON policy_documents FOR SELECT
  USING (current_setting('app.role', true) <> '');
CREATE POLICY policy_write ON policy_documents FOR ALL
  USING (current_setting('app.role', true) = 'service')
  WITH CHECK (current_setting('app.role', true) = 'service');

GRANT USAGE ON SCHEMA public TO resolvedesk_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO resolvedesk_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO resolvedesk_app;
"""


def _statements(script: str) -> list[str]:
    """Split SQL on semicolons that are outside dollar-quoted function bodies."""

    parts: list[str] = []
    buffer: list[str] = []
    inside_dollar = False
    for line in script.splitlines(keepends=True):
        if line.count("$$") % 2 == 1:
            inside_dollar = not inside_dollar
        buffer.append(line)
        if not inside_dollar and line.strip().endswith(";"):
            statement = "".join(buffer).strip()
            if statement:
                parts.append(statement)
            buffer = []
    tail = "".join(buffer).strip()
    if tail:
        parts.append(tail)
    return parts


def upgrade() -> None:
    with op.get_context().autocommit_block():
        bind = op.get_bind()
        exists = bind.execute(
            sa.text("SELECT 1 FROM pg_roles WHERE rolname = 'resolvedesk_app'")
        ).scalar()
        if not exists:
            bind.execute(
                sa.text(
                    "CREATE ROLE resolvedesk_app LOGIN PASSWORD 'resolvedesk_app' "
                    "NOSUPERUSER NOBYPASSRLS NOCREATEDB"
                )
            )
        bind.execute(
            sa.text(
                """
                DO $$
                BEGIN
                  EXECUTE format(
                    'GRANT CONNECT ON DATABASE %I TO resolvedesk_app',
                    current_database()
                  );
                END
                $$;
                """
            )
        )

    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)
    for statement in _statements(RLS_SQL):
        op.execute(sa.text(statement))


def downgrade() -> None:
    op.execute(sa.text("DROP TRIGGER IF EXISTS policy_search_trg ON policy_documents"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS policy_search_update()"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS app_is_staff()"))
    Base.metadata.drop_all(bind=op.get_bind())
