"""Check grounded citations and missing-evidence behaviour without an API key."""

import unittest
from unittest.mock import MagicMock, patch

from src.rag import include_course_directory, include_next_chunks, UNAVAILABLE, EMBEDDING_MODEL, Citation, ModelAnswer, answer_question, retrieve, validate_answer


class GroundingTests(unittest.TestCase):
    def test_retrieve_includes_cover_without_duplicate_passages(self):
        """Keep document title context alongside vector search, without repeating it."""
        collection = MagicMock()
        collection.count.return_value = 2
        collection.metadata = {"embedding_model": EMBEDDING_MODEL}
        collection.get.return_value = {
            "ids": ["cover"],
            "documents": ["Sample course handbook"],
            "metadatas": [{"page_number": 1, "source": "handbook.pdf"}],
        }
        cover = {"page_number": 1, "text": "Sample course handbook", "source": "handbook.pdf", "source_type": "Handbook", "url": None}
        for initial in ([], [cover]):
            with patch("src.rag.get_collection", return_value=collection):
                with patch("src.rag.embed_texts", return_value=[[1, 0]]):
                    with patch("src.rag.search_chunks", return_value=list(initial)):
                        passages = retrieve("What is the course called?")
            self.assertEqual(passages, [cover])

    passages = [{"page_number": 12, "text": "Students must attend all scheduled sessions."}]

    def test_valid_quote_produces_page_reference(self):
        """Check that a quote found in the evidence produces its supporting page reference."""
        result = ModelAnswer(answer="All scheduled sessions require attendance.", citations=[
            Citation(passage_id=1, quote="attend all scheduled sessions")])
        self.assertEqual(validate_answer(result, self.passages)["source"], "Student Handbook - Page 12")

    def test_invented_page_or_quote_or_missing_citation_is_rejected(self):
        """Check that unsupported quotes, pages, or missing citations lead to an unavailable answer."""
        for citations in ([], [Citation(passage_id=99, quote="attend all scheduled sessions")],
                          [Citation(passage_id=1, quote="Attendance is optional")]):
            result = ModelAnswer(answer="Unsupported answer", citations=citations)
            self.assertEqual(validate_answer(result, self.passages),
                             {"answer": "I could not find that information in the available knowledge base.", "source": None})

    def test_model_abstention_has_no_page_reference(self):
        """Check that a model's unavailable answer does not claim a supporting page."""
        result = ModelAnswer(answer="I could not find that information in the available knowledge base.", citations=[])
        self.assertIsNone(validate_answer(result, self.passages)["source"])

    def test_empty_retrieval_skips_model_request(self):
        """Check that no model request is made when retrieval finds no passages."""
        with patch("src.rag.retrieve", return_value=[]), patch("src.rag.generate_answer") as model:
            self.assertEqual(answer_question("Unknown?"),
                             {"answer": "I could not find that information in the available knowledge base.", "source": None})
        model.assert_not_called()

    def test_question_and_retrieved_context_reach_generator(self):
        """Check that the answer generator receives the question and its retrieved passages."""
        response = ModelAnswer(answer="Attendance is required.", citations=[
            Citation(passage_id=1, quote="attend all scheduled sessions")])
        with patch("src.rag.retrieve", return_value=self.passages):
            with patch("src.rag.generate_answer", return_value=response) as model:
                result = answer_question("What is required?")
        model.assert_called_once_with("What is required?", self.passages)
        self.assertEqual(result["source"], "Student Handbook - Page 12")


class MixedSourceTests(unittest.TestCase):
    passages = [
        {"source_type": "Handbook", "source": "Handbook.pdf", "page_number": 12,
         "text": "Students must attend all scheduled sessions."},
        {"source_type": "Website", "url": "https://www.zaio.io/programmes", "page_number": None,
         "text": "Our programmes include Software Development and Data Science."},
    ]

    def test_website_answer_uses_saved_url(self):
        """A website quote returns its stored URL without a PDF page number."""
        answer = ModelAnswer(answer="Data Science is offered.", citations=[
            Citation(passage_id=2, quote="Data Science")])
        self.assertEqual(validate_answer(answer, self.passages)["source"], self.passages[1]["url"])

    def test_quote_cannot_be_attributed_to_another_source(self):
        """A quote existing elsewhere in context does not validate the wrong passage."""
        answer = ModelAnswer(answer="Data Science is offered.", citations=[
            Citation(passage_id=1, quote="Data Science")])
        self.assertEqual(validate_answer(answer, self.passages), {"answer": UNAVAILABLE, "source": None})

    def test_answer_can_cite_both_sources_without_duplicate_labels(self):
        """Preserve handbook and website references when both support an answer."""
        answer = ModelAnswer(answer="Attendance is required; Data Science is offered.", citations=[
            Citation(passage_id=1, quote="attend all scheduled sessions"),
            Citation(passage_id=2, quote="Data Science"),
            Citation(passage_id=2, quote="Software Development")])
        self.assertEqual(validate_answer(answer, self.passages)["source"],
                         "Student Handbook - Page 12; https://www.zaio.io/programmes")

    def test_one_invalid_citation_rejects_the_whole_answer(self):
        """Do not return a partially unsupported answer."""
        answer = ModelAnswer(answer="Unsupported combined answer", citations=[
            Citation(passage_id=1, quote="attend all scheduled sessions"),
            Citation(passage_id=2, quote="Guaranteed free tuition")])
        self.assertEqual(validate_answer(answer, self.passages), {"answer": UNAVAILABLE, "source": None})


class NeighbourContextTests(unittest.TestCase):
    def test_split_answer_gets_its_next_chunk_from_the_same_source(self):
        """Recover the answer after a FAQ question cut off at a chunk boundary."""
        collection = MagicMock()
        collection.get.return_value = {
            "ids": ["https://www.zaio.io/programmes-chunk-1"],
            "documents": ["No prior tech experience is needed."],
            "metadatas": [{"source":"https://www.zaio.io/programmes", "source_type":"Website", "url":"https://www.zaio.io/programmes"}],
        }
        first = {"chunk_id":"https://www.zaio.io/programmes-chunk-0", "source":"https://www.zaio.io/programmes", "text":"Do I need experience?"}
        expanded = include_next_chunks(collection, [first])
        self.assertEqual(len(expanded), 2)
        self.assertEqual(expanded[1]["text"], "No prior tech experience is needed.")
        self.assertEqual(expanded[1]["url"], first["source"])
        collection.get.assert_called_once_with(ids=["https://www.zaio.io/programmes-chunk-1"],include=["documents", "metadatas"])

    def test_existing_neighbour_is_not_added_again(self):
        """Do not duplicate adjacent passages already returned by vector search."""
        collection = MagicMock()
        collection.get.return_value = {"ids":[], "documents":[], "metadatas":[]}
        passages = [{"chunk_id":"source-chunk-0", "source":"source"}, {"chunk_id":"source-chunk-1", "source":"source"}]
        self.assertEqual(include_next_chunks(collection, passages), passages)
        collection.get.assert_called_once_with(ids=["source-chunk-2"],include=["documents", "metadatas"])

    def test_neighbour_metadata_cannot_switch_sources(self):
        """Ignore a record with a source that does not match the original passage."""
        collection = MagicMock()
        collection.get.return_value = {"ids":["source-chunk-1"], "documents":["Other information"], "metadatas":[{"source":"another-source"}]}
        passages = [{"chunk_id":"source-chunk-0", "source":"source"}]
        self.assertEqual(include_next_chunks(collection, passages), passages)


class CourseDirectoryTests(unittest.TestCase):
    def test_course_question_keeps_directory_order_and_avoids_duplicates(self):
        """Give broad course questions the directory's saved names in page order."""
        url = "https://www.zaio.io/programmes"
        collection = MagicMock()
        collection.get.return_value = {
            "ids":[url+"-chunk-10", url+"-chunk-2"],
            "documents":["Data Science", "Software Development"],
            "metadatas":[{"source":url,"url":url}, {"source":url,"url":url}],
        }
        initial = [{"chunk_id":url+"-chunk-2", "text":"Software Development"}]
        passages = include_course_directory(collection,"What courses does ZAIO offer?",initial)
        self.assertEqual([chunk["text"] for chunk in passages], ["Software Development", "Data Science"])
        self.assertEqual(passages[0]["url"], url)

    def test_unrelated_or_handbook_question_does_not_load_directory(self):
        """Keep this added context specific to website course-list requests."""
        collection = MagicMock()
        for question in ("What is the Wi-Fi password?", "What courses are covered in the handbook?"):
            self.assertEqual(include_course_directory(collection,question,[]),[])
        collection.get.assert_not_called()


if __name__ == "__main__":
    unittest.main()
