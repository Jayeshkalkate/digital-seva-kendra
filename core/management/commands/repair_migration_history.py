"""Repair a database that was created under an older Django app label.

Symptom this fixes
------------------
    InconsistentMigrationHistory: Migration admin.0001_initial is applied before
    its dependency core.0001_initial on database 'default'.

Cause: the project was renamed/rebranded, so the records in ``django_migrations``
(and often the table names and content types) still carry the OLD app label while
the code now uses the label ``core``. Django therefore believes no ``core``
migration has ever run, although all the data is still in the database.

What this command does (nothing is deleted)
-------------------------------------------
1. Finds the old app label by comparing the migration names stored in
   ``django_migrations`` with the migration files shipped in ``core/migrations``.
2. Renames the old tables ``<old>_xxx`` -> ``core_xxx`` (only if the target name
   is free), so every user, application, payment and document row is preserved.
3. Re-labels ``django_content_type`` rows so permissions, groups and admin log
   entries keep pointing at the right models.
4. Re-labels the ``django_migrations`` rows to ``core``.

Everything runs in ONE transaction: if anything fails, nothing is changed.

Usage
-----
    python manage.py repair_migration_history                 # dry run (read only)
    python manage.py repair_migration_history --apply         # really do it
    python manage.py repair_migration_history --apply --if-needed   # silent no-op when healthy
    python manage.py repair_migration_history --old-label NAME      # force a label

Take a Neon backup branch (or pg_dump) BEFORE using --apply.
"""
from pathlib import Path

from django.apps import apps
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

NEW_LABEL = "core"
# Labels that can never be a legacy label of this project.
PROTECTED_LABELS = {
    "admin", "auth", "contenttypes", "sessions", "messages", "staticfiles",
    "cloudinary", "cloudinary_storage", NEW_LABEL,
}


class Command(BaseCommand):
    help = "Re-label legacy migration history/tables/content types to the 'core' app without losing data."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Actually modify the database (default is a dry run).")
        parser.add_argument("--if-needed", action="store_true", help="Exit quietly when no repair is required.")
        parser.add_argument("--old-label", default="", help="Force the legacy app label instead of auto-detecting it.")
        parser.add_argument(
            "--assume-schema-current",
            action="store_true",
            help=(
                "Only for the case where core_* tables exist but django_migrations has no rows for them at all. "
                "Records every core migration as applied WITHOUT running it. Use only after a backup."
            ),
        )

    # ------------------------------------------------------------------ helpers
    def log(self, message, style=None):
        if self.quiet:
            return
        self.stdout.write(style(message) if style else message)

    def disk_migration_names(self):
        folder = Path(apps.get_app_config(NEW_LABEL).path) / "migrations"
        return {p.stem for p in folder.glob("0*.py")}

    def q(self, name):
        return connection.ops.quote_name(name)

    def recorded(self, cursor):
        cursor.execute("SELECT app, name FROM django_migrations")
        result = {}
        for app, name in cursor.fetchall():
            result.setdefault(app, set()).add(name)
        return result

    def detect_old_label(self, recorded, disk_names, forced):
        if forced:
            if forced in PROTECTED_LABELS:
                raise CommandError(f"'{forced}' cannot be used as a legacy label.")
            return forced
        best, best_score = None, 0
        for app, names in recorded.items():
            if app in PROTECTED_LABELS:
                continue
            score = len(names & disk_names)
            if score > best_score:
                best, best_score = app, score
        # at least 3 identical migration names (e.g. 0001_initial, 0002_service_icon_color ...)
        return best if best_score >= 3 else None

    # ------------------------------------------------------------------ main
    def handle(self, *args, **options):
        self.quiet = False
        apply_changes = options["apply"]
        if_needed = options["if_needed"]

        with connection.cursor() as cursor:
            tables = set(connection.introspection.table_names(cursor))
            if "django_migrations" not in tables:
                if not if_needed:
                    self.stdout.write("django_migrations does not exist yet: fresh database, nothing to repair.")
                return
            recorded = self.recorded(cursor)
            disk_names = self.disk_migration_names()
            core_recorded = recorded.get(NEW_LABEL, set())
            old_label = self.detect_old_label(recorded, disk_names, options["old_label"])
            core_tables_present = "core_user" in tables

            healthy = bool(core_recorded) or (not old_label and not core_tables_present)
            if healthy and not options["assume_schema_current"]:
                self.quiet = if_needed
                self.log(f"OK: {len(core_recorded)} '{NEW_LABEL}' migrations recorded; no legacy label found.", self.style.SUCCESS)
                return

            if not old_label:
                self.quiet = False
                if core_tables_present and options["assume_schema_current"]:
                    return self.fake_all(cursor, disk_names, recorded, apply_changes)
                if core_tables_present:
                    self.stdout.write(self.style.WARNING(
                        "core_* tables exist but django_migrations has no 'core' rows and no legacy label was found.\n"
                        "If you are SURE the tables match the current models (take a backup first), run:\n"
                        "    python manage.py repair_migration_history --assume-schema-current --apply"
                    ))
                    return
                raise CommandError("Could not detect a legacy label. Pass --old-label NAME (see: SELECT DISTINCT app FROM django_migrations).")

            self.log(f"Legacy app label detected: '{old_label}'", self.style.WARNING)
            self.log(f"  migrations recorded under it: {len(recorded[old_label])} / {len(disk_names)} on disk")

            plan = self.build_plan(cursor, tables, old_label, recorded)
            self.print_plan(plan)

            if not apply_changes:
                self.stdout.write(self.style.WARNING("\nDRY RUN: nothing was changed. Re-run with --apply after taking a backup."))
                return

            with transaction.atomic():
                self.execute_plan(cursor, plan)
            self.stdout.write(self.style.SUCCESS(
                "\nDone. Now run:  python manage.py migrate --plan   then   python manage.py migrate"
            ))

    # ------------------------------------------------------------------ planning
    def build_plan(self, cursor, tables, old_label, recorded):
        prefix = f"{old_label}_"
        renames, skipped = [], []
        for table in sorted(tables):
            if not table.startswith(prefix):
                continue
            target = f"{NEW_LABEL}_{table[len(prefix):]}"
            if target in tables:
                skipped.append((table, target))
            else:
                renames.append((table, target))

        cursor.execute("SELECT id, model FROM django_content_type WHERE app_label = %s", [old_label])
        old_cts = cursor.fetchall()
        cursor.execute("SELECT model FROM django_content_type WHERE app_label = %s", [NEW_LABEL])
        existing_core_models = {row[0] for row in cursor.fetchall()}
        ct_move = [(pk, m) for pk, m in old_cts if m not in existing_core_models]
        ct_conflict = [(pk, m) for pk, m in old_cts if m in existing_core_models]

        mig_move = sorted(recorded[old_label] - recorded.get(NEW_LABEL, set()))
        return {
            "old": old_label, "renames": renames, "skipped": skipped,
            "ct_move": ct_move, "ct_conflict": ct_conflict, "mig_move": mig_move,
        }

    def print_plan(self, plan):
        self.log(f"\nTables to rename ({len(plan['renames'])}):")
        for old, new in plan["renames"]:
            self.log(f"  {old}  ->  {new}")
        if plan["skipped"]:
            self.log(self.style.WARNING("Tables NOT renamed because the target already exists:"))
            for old, new in plan["skipped"]:
                self.log(f"  {old}  (target {new} exists - review manually)")
        self.log(f"\nContent types to re-label: {len(plan['ct_move'])}")
        if plan["ct_conflict"]:
            self.log(self.style.WARNING(f"Content types left alone (core already has them): {[m for _, m in plan['ct_conflict']]}"))
        self.log(f"Migration records to re-label: {len(plan['mig_move'])}")

    def execute_plan(self, cursor, plan):
        old = plan["old"]
        for src, dst in plan["renames"]:
            cursor.execute(f"ALTER TABLE {self.q(src)} RENAME TO {self.q(dst)}")
        for pk, _model in plan["ct_move"]:
            cursor.execute("UPDATE django_content_type SET app_label = %s WHERE id = %s", [NEW_LABEL, pk])
        for name in plan["mig_move"]:
            cursor.execute(
                "UPDATE django_migrations SET app = %s WHERE app = %s AND name = %s",
                [NEW_LABEL, old, name],
            )
        # Any duplicate legacy rows that could not be moved are harmless but confusing: leave them, report them.
        cursor.execute("SELECT COUNT(*) FROM django_migrations WHERE app = %s", [old])
        left = cursor.fetchone()[0]
        if left:
            self.stdout.write(self.style.WARNING(f"{left} legacy migration rows remain under '{old}' (duplicates); they are ignored by Django."))

    def fake_all(self, cursor, disk_names, recorded, apply_changes):
        missing = sorted(disk_names - recorded.get(NEW_LABEL, set()))
        self.stdout.write(f"core_* tables exist; {len(missing)} migrations would be recorded as applied WITHOUT running them.")
        if not apply_changes:
            self.stdout.write(self.style.WARNING("DRY RUN: add --apply to record them."))
            return
        with transaction.atomic():
            for name in missing:
                cursor.execute(
                    "INSERT INTO django_migrations (app, name, applied) VALUES (%s, %s, CURRENT_TIMESTAMP)",
                    [NEW_LABEL, name],
                )
        self.stdout.write(self.style.SUCCESS("Recorded. Now run: python manage.py migrate --plan && python manage.py makemigrations --check --dry-run"))
