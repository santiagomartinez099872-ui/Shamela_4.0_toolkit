"""Test selection with the available Python, without importing the 3.12-only CLI."""
import os
import unittest

path = os.path.join(os.path.dirname(__file__), '..', 'tools', 'bok2shamela.py')
with open(path, encoding='utf-8') as f:
    source = f.read()
start = source.index('def parse_id_spec(')
end = source.index('\ndef cmd_oldscan(', start)
namespace = {}
exec(source[start:end], namespace)
select = namespace['select_requested_old_rows']


class SelectionTests(unittest.TestCase):
    def test_all_selected_present(self):
        rows = [{'bkid': 2}, {'bkid': '3'}, {'bkid': 4}]
        self.assertEqual(select(rows, '2-3'), rows[:2])

    def test_partial_missing_aborts_with_identifiers(self):
        with self.assertRaisesRegex(ValueError, r'3, 8.*No books were imported'):
            select([{'bkid': 2}], '2,3,8')

    def test_all_missing_aborts(self):
        with self.assertRaisesRegex(ValueError, r'5.*No books were imported'):
            select([], '5')


if __name__ == '__main__':
    unittest.main()
