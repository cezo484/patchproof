import unittest

from pagination import page, page_count


class PaginationTests(unittest.TestCase):
    def setUp(self):
        self.items = list(range(1, 26))

    def test_first_page_has_page_size_items(self):
        self.assertEqual(page(self.items, 1, 10), list(range(1, 11)))

    def test_second_page_has_page_size_items(self):
        self.assertEqual(page(self.items, 2, 10), list(range(11, 21)))

    def test_last_page_has_remainder(self):
        self.assertEqual(page(self.items, 3, 10), [21, 22, 23, 24, 25])

    def test_page_count(self):
        self.assertEqual(page_count(25, 10), 3)


if __name__ == "__main__":
    unittest.main()
