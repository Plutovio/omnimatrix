import os
import sqlite3
import datetime
from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import connection

BACKUP_HEARTBEAT_FILE = Path(settings.BASE_DIR) / '.backup_heartbeat'


class Command(BaseCommand):
    help = "Creates an online hot backup of the SQLite database using sqlite3.Connection.backup and prunes older backups."

    def add_arguments(self, parser):
        parser.add_argument(
            '--keep',
            type=int,
            default=getattr(settings, 'BACKUP_KEEP', 14),
            help='Number of most recent backups to keep (default: 14).',
        )
        parser.add_argument(
            '--dir',
            type=str,
            default=getattr(settings, 'BACKUP_DIR', os.path.join(settings.BASE_DIR, 'backups')),
            help='Directory to store backups.',
        )

    def handle(self, *args, **options):
        keep = options['keep']
        backup_dir = Path(options['dir'])
        backup_dir.mkdir(parents=True, exist_ok=True)

        db_engine = settings.DATABASES['default']['ENGINE']
        if 'sqlite' not in db_engine:
            self.stdout.write(self.style.WARNING("Default database engine is not SQLite. Skipping SQLite online backup."))
            return

        now = datetime.datetime.now()
        timestamp = now.strftime('%Y%m%d_%H%M%S')
        backup_path = backup_dir / f"omnimatrix_backup_{timestamp}.sqlite3"

        self.stdout.write(f"Initiating online SQLite backup to: {backup_path}")

        # Ensure Django DB connection is opened
        connection.ensure_connection()
        source_conn = connection.connection
        dest_conn = sqlite3.connect(str(backup_path))

        try:
            with dest_conn:
                source_conn.backup(dest_conn, pages=100)
            dest_conn.close()

            # Touch heartbeat
            try:
                BACKUP_HEARTBEAT_FILE.write_text(now.isoformat())
            except Exception:
                pass

            backup_size = backup_path.stat().st_size
            self.stdout.write(self.style.SUCCESS(f"Backup completed successfully ({backup_size} bytes)."))

            # Prune older backups
            existing_backups = sorted(
                backup_dir.glob("omnimatrix_backup_*.sqlite3"),
                key=lambda p: p.stat().st_mtime,
                reverse=True
            )

            if len(existing_backups) > keep:
                for old_backup in existing_backups[keep:]:
                    try:
                        old_backup.unlink()
                        self.stdout.write(f"Pruned old backup: {old_backup.name}")
                    except Exception as err:
                        self.stderr.write(f"Failed to prune {old_backup}: {err}")

        except Exception as exc:
            self.stderr.write(self.style.ERROR(f"Backup failed: {exc}"))
            try:
                dest_conn.close()
            except Exception:
                pass
            if backup_path.exists():
                try:
                    backup_path.unlink()
                except Exception:
                    pass
            raise
