import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools'))
import fast_dup


class FuzzyAuthorTests(unittest.TestCase):
    def setUp(self):
        self.title = 'abcdefghijklmno'
        self.near_title = 'abcdefghijklmnz'
        self.author = 'زيد بن ثابت'
        self.other = 'عمر بن الخطاب'
        self.cache = [(1, self.title, self.author, fast_dup.match_key(self.title),
                       fast_dup.match_key(self.author))]
        self.index = fast_dup.FastDupIndex(self.cache)

    def test_fuzzy_conflicting_authors_not_duplicate(self):
        self.assertEqual(self.index.find(self.near_title, self.other), [])

    def test_fuzzy_compatible_or_unknown_author_still_matches(self):
        self.assertEqual(len(self.index.find(self.near_title, self.author)), 1)
        self.assertEqual(len(self.index.find(self.near_title, '')), 1)

    def test_fallback_has_same_author_rule(self):
        path = os.path.join(os.path.dirname(__file__), '..', 'tools', 'bok2shamela.py')
        with open(path, encoding='utf-8') as f:
            source = f.read()
        start = source.index('def find_existing_books(')
        end = source.index('\ndef describe_existing(', start)
        import difflib
        namespace = {'_match_key': fast_dup.match_key, '_word_aligned': fast_dup._word_aligned,
                     'difflib': difflib, 'edition_from_title': lambda _: set()}
        exec(source[start:end], namespace)
        find = namespace['find_existing_books']
        self.assertEqual(find(self.cache, self.near_title, self.other), [])
        self.assertEqual(len(find(self.cache, self.near_title, self.author)), 1)

if __name__ == '__main__':
    unittest.main()
