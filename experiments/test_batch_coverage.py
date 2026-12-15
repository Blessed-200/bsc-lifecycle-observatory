import unittest

from audit_batch_coverage import partition


class PartitionTest(unittest.TestCase):
    def test_cursor_not_coverage(self):
        self.assertEqual(partition(2, 9, []), {'unknown_in_this_archive': 8})

    def test_overlap_and_no_double_count(self):
        self.assertEqual(partition(1, 8, [(1, 3, 'claimed_empty'), (2, 3, 'claimed_empty'),
                                          (3, 5, 'claimed_nonempty_range')]),
                         {'claimed_empty': 2, 'claimed_overlap_mixed': 1,
                          'claimed_nonempty_range': 2, 'unknown_in_this_archive': 3})

    def test_bounds_and_adjacency(self):
        self.assertEqual(partition(4, 7, [(1, 4, 'claimed_empty'), (5, 10, 'claimed_empty')]),
                         {'claimed_empty': 4})

    def test_not_started(self):
        self.assertEqual(partition(4, 3, []), {})


if __name__ == '__main__':
    unittest.main()
