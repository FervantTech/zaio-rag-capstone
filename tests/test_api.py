"""Check the HTTP contract without making external model calls."""

import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from src.api import app
from src.rag import ModelError, SetupError


class ApiTests(unittest.TestCase):
    def setUp(self):
        """Prepare a fresh test client or temporary database before each test."""
        token_patch = patch("src.api.get_api_token", return_value="")
        token_patch.start()
        self.addCleanup(token_patch.stop)
        self.client = TestClient(app)

    def test_answer_and_page_are_returned_as_json(self):
        """Check that a valid question returns an answer and page in the expected JSON format."""
        expected = {"answer": "Attendance is required.", "source": "Student Handbook - Page 12"}
        with patch("src.api.answer_question", return_value=expected) as service:
            response = self.client.post("/ask", json={"question": " Attendance? "})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), expected)
        service.assert_called_once_with("Attendance?")

    def test_unavailable_answer_has_no_source(self):
        """Check that an unavailable answer has no claimed source page."""
        expected = {"answer": "I could not find that information in the available knowledge base.", "source": None}
        with patch("src.api.answer_question", return_value=expected):
            self.assertEqual(self.client.post("/ask", json={"question": "Unknown?"}).json(), expected)

    def test_website_source_passes_through_the_full_answer_pipeline(self):
        """Exercise retrieval-to-JSON flow with only the external model mocked."""
        from src.rag import Citation, ModelAnswer
        passage = {"source_type": "Website", "url": "https://www.zaio.io/programmes",
                   "page_number": None, "text": "We offer Data Science."}
        answer = ModelAnswer(answer="ZAIO offers Data Science.", citations=[
            Citation(passage_id=1, quote="We offer Data Science.")])
        with patch("src.rag.retrieve", return_value=[passage]), patch("src.rag.generate_answer", return_value=answer):
            response = self.client.post("/ask", json={"question": "What does ZAIO offer?"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"answer": "ZAIO offers Data Science.", "source": passage["url"]})

    def test_invalid_requests_are_rejected_before_model_calls(self):
        """Check that invalid input is rejected before any answer-generation call."""
        with patch("src.api.answer_question") as service:
            for payload in ({}, {"question": " "}, {"question": None},
                            {"question": 42}, {"question": "x" * 2001},
                            {"question": "hello", "extra": True}):
                with self.subTest(payload_type=str(type(payload.get("question")))):
                    self.assertEqual(self.client.post("/ask", json=payload).status_code, 422)
            self.assertEqual(self.client.post("/ask", content="{invalid",
                             headers={"Content-Type": "application/json"}).status_code, 422)
            service.assert_not_called()

    def test_service_errors_are_distinct_from_missing_answers(self):
        """Check that service failures produce errors instead of pretending evidence is missing."""
        for error, expected_status in ((SetupError("Configure Gemini."), 503),
                                       (ModelError("Quota reached."), 502),
                                       (RuntimeError("private detail"), 500)):
            with self.subTest(expected_status=expected_status):
                with patch("src.api.answer_question", side_effect=error):
                    response = self.client.post("/ask", json={"question": "Question?"})
                self.assertEqual(response.status_code, expected_status)
                self.assertNotIn("private detail", response.text)


class ApiAuthenticationTests(unittest.TestCase):
    def test_missing_or_wrong_key_never_calls_answer_service(self):
        """Protect the model endpoint before doing any potentially metered work."""
        with patch("src.api.get_api_token", return_value="test-access-key"), patch("src.api.answer_question") as service:
            client = TestClient(app)
            for headers in ({}, {"X-RAG-API-Key": "wrong-key"}):
                response = client.post("/ask", json={"question": "Hello"}, headers=headers)
                self.assertEqual(response.status_code, 401)
            service.assert_not_called()

    def test_correct_key_allows_request(self):
        """Allow n8n to call the endpoint when its shared access key matches."""
        expected = {"answer": "Test response", "source": "https://www.zaio.io/about"}
        with patch("src.api.get_api_token", return_value="test-access-key"), patch("src.api.answer_question", return_value=expected):
            response = TestClient(app).post("/ask", json={"question": "Hello"},
                                            headers={"X-RAG-API-Key": "test-access-key"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), expected)

    def test_environment_token_is_read_without_revealing_it(self):
        """Prefer an explicitly configured environment value over the local file."""
        from src.api import get_api_token
        with patch.dict("os.environ", {"RAG_API_TOKEN": "test-access-key"}):
            self.assertEqual(get_api_token(), "test-access-key")


if __name__ == "__main__":
    unittest.main()
