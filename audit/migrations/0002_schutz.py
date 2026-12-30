from django.db import migrations

SCHUTZ = """
CREATE FUNCTION audit_schutz() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        IF OLD.zeitpunkt < now() - make_interval(days => COALESCE(
            (SELECT audit_frist_tage FROM verwaltung_einstellungen WHERE id = 1), 365))
        THEN
            RETURN OLD;
        END IF;
    END IF;
    RAISE EXCEPTION 'Audit-Einträge sind geschützt (%)', TG_OP;
END $$;
CREATE TRIGGER audit_schutz_zeile BEFORE UPDATE OR DELETE ON audit_eintrag
    FOR EACH ROW EXECUTE FUNCTION audit_schutz();
CREATE TRIGGER audit_schutz_tabelle BEFORE TRUNCATE ON audit_eintrag
    FOR EACH STATEMENT EXECUTE FUNCTION audit_schutz();
"""
ENTFERNEN = """
DROP TRIGGER audit_schutz_tabelle ON audit_eintrag;
DROP TRIGGER audit_schutz_zeile ON audit_eintrag;
DROP FUNCTION audit_schutz();
"""


class Migration(migrations.Migration):
    dependencies = [("audit", "0001_initial"), ("verwaltung", "0001_initial")]
    operations = [migrations.RunSQL(SCHUTZ, ENTFERNEN)]
