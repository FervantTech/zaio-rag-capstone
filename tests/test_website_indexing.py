"""Check website ingestion in a temporary mixed-source database, without model calls."""

import tempfile
import unittest
from unittest.mock import patch

from src.index_website import index_pages
from src.read_pdf import EMBEDDING_MODEL
from src.vector_store import get_collection, search_chunks, store_chunks


class WebsiteIndexTests(unittest.TestCase):
    def setUp(self):
        """Start each test with one saved handbook passage."""
        self.directory = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.directory.cleanup)
        self.collection = get_collection(self.directory.name)
        store_chunks(self.collection, [{"text": "Attendance requirement", "page_number": 12}],
                     [[1.0, 0.0]], "Handbook.pdf", EMBEDDING_MODEL)

    def test_index_and_refresh_website_preserves_handbook(self):
        """Store overlapping website chunks, retrieve a URL, then refresh only that page."""
        pages = [{"url": "https://www.zaio.io/courses", "text": "a" * 900}]
        with patch('src.index_website.embed_chunks', return_value=[[0.0, 1.0], [0.0, 1.0]]) as embed:
            report = index_pages(pages, self.collection)
        chunks = embed.call_args.args[0]
        self.assertEqual([len(chunk["text"]) for chunk in chunks], [800, 200])
        self.assertEqual(chunks[0]["text"][-100:], chunks[1]["text"][:100])
        self.assertEqual(report[0]["chunks"], 2)
        self.assertEqual(self.collection.count(), 3)
        match = search_chunks(self.collection, [0.0, 1.0])[0]
        self.assertEqual(match["url"], pages[0]["url"])
        self.assertIsNone(match["page_number"])

        pages[0]["text"] = "Updated course details"
        with patch('src.index_website.embed_chunks', return_value=[[0.0, 1.0]]):
            index_pages(pages, self.collection)
        self.assertEqual(self.collection.count(), 2)
        handbook = self.collection.get(where={"source_type": "Handbook"})
        self.assertEqual(handbook["documents"], ["Attendance requirement"])
        self.assertEqual(handbook["metadatas"][0]["page_number"], 12)

    def test_empty_pages_leave_index_unchanged(self):
        """Do not embed or delete anything if the crawl has no usable text."""
        with patch('src.index_website.embed_chunks') as embed:
            with self.assertRaises(ValueError):
                index_pages([{"url": "https://www.zaio.io/", "text": " "}], self.collection)
        embed.assert_not_called()
        self.assertEqual(self.collection.count(), 1)

    def test_mixed_embedding_models_are_rejected(self):
        """Avoid comparing vectors produced by different models."""
        self.collection.modify(metadata={"embedding_model": "another-model"})
        with patch('src.index_website.embed_chunks') as embed:
            with self.assertRaises(ValueError):
                index_pages([{"url": "https://www.zaio.io/", "text": "Course"}], self.collection)
        embed.assert_not_called()
        self.assertEqual(self.collection.count(), 1)


if __name__ == "__main__":
    unittest.main()
