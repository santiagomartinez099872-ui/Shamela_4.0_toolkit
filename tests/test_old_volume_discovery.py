import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools'))
import olddb
import oldvol


class Reader:
    def __init__(self, ids):
        self.ids = ids
    def book_ids(self):
        return self.ids
    def close(self):
        pass


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.books = os.path.join(self.tmp.name, 'Books')
        self.archive = os.path.join(self.books, 'Archive')
        os.makedirs(self.archive)
        self.shelf = os.path.join(self.archive, '20.mdb')
        self.single = os.path.join(self.books, '226.mdb')
        for path in (self.shelf, self.single):
            with open(path, 'wb') as f:
                f.write(b'fixture')
        olddb._VOLUME_INDEX = olddb._VOLUME_ROOT = None
        olddb._CONTAINERS.clear()
        olddb._VOLUME_READERS.clear()
        self.cache = os.path.join(self.tmp.name, 'index.json')
        self.cache_patch = patch.object(olddb, '_volume_cache_path', return_value=self.cache)
        self.cache_patch.start()

    def tearDown(self):
        self.cache_patch.stop()
        olddb._VOLUME_INDEX = olddb._VOLUME_ROOT = None
        olddb._CONTAINERS.clear()
        olddb._VOLUME_READERS.clear()
        self.tmp.cleanup()

    def test_small_archive_is_inspected_and_cached(self):
        self.assertIn(self.shelf, olddb.find_volumes(self.books))
        def reader(path):
            return Reader([226, 259] if path == self.shelf else [])
        with patch.object(oldvol, 'VolumeReader', side_effect=reader), contextlib.redirect_stdout(io.StringIO()):
            found = olddb.volume_index(self.books)
        self.assertEqual(found, {226: self.shelf, 259: self.shelf})
        self.assertEqual(olddb._CONTAINERS[259], self.shelf)
        olddb._VOLUME_INDEX = None
        olddb._CONTAINERS.clear()
        with patch.object(oldvol, 'VolumeReader', side_effect=AssertionError('expected cache')):
            self.assertEqual(olddb.volume_index(self.books), found)

    def test_incomplete_scan_is_not_cached(self):
        def reader(path):
            if path == self.shelf:
                raise ValueError('unreadable')
            return Reader([])
        with patch.object(oldvol, 'VolumeReader', side_effect=reader), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, 'scan would be incomplete'):
                olddb.volume_index(self.books)
        self.assertFalse(os.path.exists(self.cache))
        self.assertIsNone(olddb._VOLUME_INDEX)
        self.assertEqual(olddb._CONTAINERS, {})

    def test_old_size_based_cache_is_invalidated(self):
        sig = olddb._volume_signature(olddb.find_volumes(self.books))
        with open(self.cache, 'w') as f:
            json.dump({'signature': sig, 'index': {}}, f)
        self.assertIsNone(olddb._load_volume_cache(self.books, sig))

    def test_different_library_does_not_reuse_index(self):
        other = os.path.join(self.tmp.name, 'other', 'Books')
        os.makedirs(other)
        with patch.object(oldvol, 'VolumeReader', return_value=Reader([226])), contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(olddb.volume_index(self.books))
            self.assertEqual(olddb.volume_index(other, debug=True), {})
            self.assertEqual(olddb._CONTAINERS, {})

    def test_import_book_files_resolves_small_volume_and_not_its_filename(self):
        # Load just the OldLibrary class: the full importer requires Python 3.12.
        import threading
        source_path = os.path.join(os.path.dirname(__file__), '..', 'tools', 'bok2shamela.py')
        with open(source_path, encoding='utf-8') as f:
            source = f.read()
        start = source.index('class OldLibrary:')
        end = source.index('\ndef read_old_book(', start)
        namespace = {'os': os, 'sys': sys, 'threading': threading}
        exec(source[start:end], namespace)
        olddb._CONTAINERS.update({226: self.shelf, 259: self.shelf})
        lib = namespace['OldLibrary'](self.tmp.name)
        found = lib.book_files()
        self.assertEqual(found[226], self.shelf)
        self.assertEqual(found[259], self.shelf)
        self.assertNotIn(20, found)

    def test_import_launcher_stops_when_discovery_fails(self):
        import import_boot
        with patch.object(olddb, 'volume_index', side_effect=RuntimeError('unreadable')), \
             contextlib.redirect_stderr(io.StringIO()):
            result = import_boot.main(['import_boot.py', os.path.join(os.path.dirname(__file__), '..', 'tools'),
                                       'oldimport', '--old', self.tmp.name])
        self.assertEqual(result, 1)

    def test_many_files_keep_open_readers_bounded(self):
        import threading
        import time
        for n in range(16115):
            with open(os.path.join(self.books, f'{1000+n}.mdb'), 'wb') as f:
                f.write(b'fixture')
        lock = threading.Lock()
        counts = {'open': 0, 'peak': 0}
        class OpenReader:
            def __init__(self, path):
                self.file = open(path, 'rb')
                with lock:
                    counts['open'] += 1
                    counts['peak'] = max(counts['peak'], counts['open'])
            def book_ids(self):
                time.sleep(0.0002)
                return []
            def close(self):
                self.file.close()
                with lock:
                    counts['open'] -= 1
        with patch.dict(os.environ, {'SHAMELA_VOLUME_WORKERS': '4'}), \
             patch.object(oldvol, 'VolumeReader', OpenReader), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(olddb.volume_index(self.books), {})
        self.assertEqual(counts['open'], 0)
        self.assertLessEqual(counts['peak'], 4)
        self.assertEqual(olddb._VOLUME_READERS, {})

    def test_reader_closes_when_book_id_scan_fails(self):
        opened = []
        class BrokenReader:
            def __init__(self, path):
                self.file = open(path, 'rb')
                opened.append(self.file)
            def book_ids(self):
                raise ValueError('broken catalogue')
            def close(self):
                self.file.close()
        with patch.object(oldvol, 'VolumeReader', BrokenReader), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, 'broken catalogue'):
                olddb.volume_index(self.books)
        self.assertTrue(opened)
        self.assertTrue(all(f.closed for f in opened))

if __name__ == '__main__':
    unittest.main()
