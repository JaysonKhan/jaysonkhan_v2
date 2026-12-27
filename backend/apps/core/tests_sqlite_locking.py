"""
The site's database is one SQLite file shared by the web workers and the crons.

2026-12: every hour at :17 the server drops its disk cache and trims the disk, so for a few seconds every read
of the file is slow. With the rollback journal a commit has to wait until no other connection is reading, and
it gave up after 5 seconds: sign-in and the LiveBridge API answered 500 "database is locked".
"""
import tempfile
from pathlib import Path
from unittest import skipUnless

from django.db import connection
from django.db.utils import ConnectionHandler
from django.test import SimpleTestCase, TestCase


class SlowReaderDoesNotBlockWritersTest(SimpleTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        # Two connections to one file, as two processes have. The short timeout only keeps a failure quick.
        database = {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': str(Path(tmp.name) / 'site.sqlite3'),
            'OPTIONS': {'timeout': 0.2},
        }
        handler = ConnectionHandler({'default': dict(database), 'other': dict(database)})
        self.reader, self.writer = handler['default'], handler['other']
        self.addCleanup(self.writer.close)
        self.addCleanup(self.reader.close)

    def test_a_commit_succeeds_while_another_connection_is_still_reading(self):
        with self.reader.cursor() as cursor:
            cursor.execute('CREATE TABLE visit (n integer)')
            cursor.executemany('INSERT INTO visit VALUES (%s)', [(n,) for n in range(50)])

        slow_read = self.reader.cursor()
        self.addCleanup(slow_read.close)
        slow_read.execute('SELECT n FROM visit')
        slow_read.fetchone()  # 49 rows still to come: the read is open, as a slow report's is

        with self.writer.cursor() as cursor:
            cursor.execute('INSERT INTO visit VALUES (999)')
            cursor.execute('SELECT COUNT(*) FROM visit')
            self.assertEqual(cursor.fetchone()[0], 51)


@skipUnless(connection.vendor == 'sqlite', 'the busy timeout is a SQLite setting')
class BusyTimeoutTest(TestCase):
    def test_a_writer_waits_twenty_seconds_for_another_writer(self):
        with connection.cursor() as cursor:
            cursor.execute('PRAGMA busy_timeout')
            self.assertEqual(cursor.fetchone()[0], 20_000)
