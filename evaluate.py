"""Record real handbook, website, and unavailable-question results through POST /ask."""

import argparse
import json
import os
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from dotenv import dotenv_values
from fastapi.testclient import TestClient

from src.api import app, get_api_token
from src import rag
from src.read_pdf import REPO_ROOT
from src.vector_store import get_collection


def source_labels(passages):
    """List retrieved source locations without copying private handbook text or paths."""
    labels = []
    for passage in passages:
        if passage.get("source_type", "Handbook") == "Website":
            label = passage.get("url")
        else:
            label = f"Student Handbook - Page {passage.get('page_number')}"
        if label and label not in labels:
            labels.append(label)
    return labels


def main():
    """Record actual model responses and their retrieved sources; never auto-grade them."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--questions", type=Path, default=REPO_ROOT / "evaluation/questions.json")
    parser.add_argument("--output", type=Path, default=REPO_ROOT / "evaluation/results.json")
    parser.add_argument("--delay", type=float, default=15, help="Seconds between model requests.")
    args = parser.parse_args()
    key = os.getenv("GEMINI_API_KEY") or dotenv_values(REPO_ROOT / ".env").get("GEMINI_API_KEY")
    if not key:
        parser.error("Set GEMINI_API_KEY privately in .env before the live evaluation.")
    if args.delay < 0:
        parser.error("--delay must not be negative.")
    questions = json.loads(args.questions.read_text(encoding="utf-8"))
    if len(questions) < 10:
        parser.error("Include at least ten meaningful questions.")
    collection = get_collection()
    indexed = collection.get(include=["metadatas"])
    indexed_sources = []
    for metadata in indexed["metadatas"]:
        if metadata.get("source_type", "Handbook") == "Website":
            label = metadata["url"]
        else:
            label = "Student Handbook"
        if label not in indexed_sources:
            indexed_sources.append(label)
    report = {
        "run_at": datetime.now(timezone.utc).isoformat(),
        "indexed_sources": indexed_sources,
        "note": "Real Gemini calls through FastAPI TestClient. Instrumentation records retrieved source labels only; answers are not mocked. Review every result.",
        "results": [],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.output.exists():
        history = args.output.parent / "history"
        history.mkdir(exist_ok=True)
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
        shutil.copy2(args.output, history / f"{args.output.stem}-{timestamp}.json")
    captured_passages = []
    original_generate = rag.generate_answer

    def capture_context(question, passages):
        """Observe the actual retrieval context, then call the real Gemini function."""
        nonlocal captured_passages
        captured_passages = passages
        return original_generate(question, passages)

    token = get_api_token()
    headers = {"X-RAG-API-Key": token} if token else {}
    with TestClient(app, headers=headers) as client:
        for index, item in enumerate(questions):
            if index:
                time.sleep(args.delay)
            captured_passages = []
            print(f"Question {index + 1}/{len(questions)} ({item['category']})...", flush=True)
            with patch("src.rag.generate_answer", side_effect=capture_context):
                response = client.post("/ask", json={"question": item["question"]})
            row = dict(item)
            row.update({"http_status":response.status_code, **response.json(),
                        "retrieved_sources":source_labels(captured_passages), "review":"pending"})
            report["results"].append(row)
            args.output.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
            print(json.dumps({"http_status":response.status_code, **response.json()},ensure_ascii=True),flush=True)
            if response.status_code != 200:
                print("Stopped after an API error. No automatic retry; earlier responses are saved.",flush=True)
                raise SystemExit(1)
    print(f"Saved {len(report['results'])} real responses for review.",flush=True)


if __name__ == "__main__":
    main()
