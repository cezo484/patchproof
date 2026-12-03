"""Pagination helper for the demo service."""


def page(items, page_number, page_size):
    """Return one page of items (1-based page numbers)."""
    start = (page_number - 1) * page_size
    end = start + page_size + 1
    return items[start:end]


def page_count(total_items, page_size):
    if page_size <= 0:
        raise ValueError("page_size must be positive")
    return -(-total_items // page_size)
