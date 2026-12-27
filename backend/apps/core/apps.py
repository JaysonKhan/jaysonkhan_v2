from django.apps import AppConfig
from django.db.backends.signals import connection_created


def use_sqlite_wal(sender, connection, **kwargs):
    """With the rollback journal a commit waits until no other connection is reading the file; one slow read
    (the hourly cache drop at :17 makes them slow) was enough for "database is locked" (500). In WAL mode
    readers and a writer do not wait for each other. The mode is stored in the file: after the first time
    this only reads it back. An in-memory test database ignores it."""
    if connection.vendor == 'sqlite':
        with connection.cursor() as cursor:
            cursor.execute('PRAGMA journal_mode=WAL')


class CoreConfig(AppConfig):
    name = 'core'

    def ready(self):
        connection_created.connect(use_sqlite_wal)

        # Add 'xo' to Django's LANG_INFO so get_language_info('xo') and the
        # i18n template tags don't raise KeyError. Mutate the dict in place
        # rather than replacing it, so that module-level imports of
        # `LANG_INFO` (e.g. in trans_real.py) see the change.
        import django.conf.locale as _locale
        _locale.LANG_INFO['xo'] = {
            'bidi': False,
            'code': 'xo',
            'name': 'Khorezm Uzbek',
            'name_local': 'Xorazmcha',
        }
