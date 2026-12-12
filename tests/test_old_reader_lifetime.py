import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools'))
import fastimport
import fastjet


class ReaderLifetimeTests(unittest.TestCase):
    def test_small_indexed_file_is_closed_even_on_read_failure(self):
        class Reader:
            def __init__(self, path, **kwargs):
                self.handle = open(path, 'rb')
                instances.append(self)
            def has_table(self, name):
                raise RuntimeError('simulated read error')
            def close(self):
                self.handle.close()
        instances = []
        with tempfile.NamedTemporaryFile() as f:
            with patch.object(fastjet, 'FastVolumeReader', Reader):
                with self.assertRaisesRegex(RuntimeError, 'simulated read error'):
                    fastimport.fast_read_old_book(None, {'bkid': 259}, f.name, None, None, None,
                                                  volume_reader_fn=lambda _: self.fail('cached'),
                                                  container_map={259: f.name})
        self.assertTrue(instances[0].handle.closed)

    def test_reader_constructor_closes_file_after_catalogue_error(self):
        with tempfile.NamedTemporaryFile() as f:
            f.write(b'\x00\x01\x00\x00' + b'\x00' * 28)
            f.flush()
            opened = []
            actual_open = open
            def tracked_open(*args, **kwargs):
                handle = actual_open(*args, **kwargs)
                opened.append(handle)
                return handle
            with patch('builtins.open', side_effect=tracked_open), \
                 patch.object(fastjet.FastVolumeReader, '_scan_chunks'), \
                 patch.object(fastjet.FastVolumeReader, '_parse_catalog', side_effect=ValueError('bad')):
                with self.assertRaisesRegex(ValueError, 'bad'):
                    fastjet.FastVolumeReader(f.name)
            self.assertTrue(opened[0].closed)

if __name__ == '__main__':
    unittest.main()
