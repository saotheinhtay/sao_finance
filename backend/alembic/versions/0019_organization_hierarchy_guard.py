"""Enforce holding-to-partner hierarchy at the database boundary.

Revision ID: 0019_organization_hierarchy_guard
Revises: 0018_audit_event_rls
"""
from alembic import op

revision = "0019_organization_hierarchy_guard"
down_revision = "0018_audit_event_rls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE FUNCTION enforce_organization_hierarchy()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        DECLARE
            parent_type text;
        BEGIN
            IF NEW.parent_id IS NULL THEN
                RETURN NEW;
            END IF;

            IF NEW.organization_type::text <> 'partner' THEN
                RAISE EXCEPTION 'only partner organizations may have a parent'
                    USING ERRCODE = '23514';
            END IF;

            SELECT organization_type::text
              INTO parent_type
              FROM organizations
             WHERE id = NEW.parent_id;

            IF parent_type IS DISTINCT FROM 'holding' THEN
                RAISE EXCEPTION 'a partner parent must be a holding organization'
                    USING ERRCODE = '23514';
            END IF;

            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER organizations_hierarchy_guard
        BEFORE INSERT OR UPDATE OF parent_id, organization_type
        ON organizations
        FOR EACH ROW EXECUTE FUNCTION enforce_organization_hierarchy()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS organizations_hierarchy_guard ON organizations")
    op.execute("DROP FUNCTION IF EXISTS enforce_organization_hierarchy()")
