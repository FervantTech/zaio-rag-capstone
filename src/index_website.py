"""Crawl ZAIO pages and save their embeddings beside the handbook in ChromaDB."""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from src.read_pdf import EMBEDDING_MODEL, REPO_ROOT, chunk_text, embed_chunks
from src.read_website import crawl_site
from src.vector_store import DB_PATH, get_collection, store_chunks


def index_pages(pages, collection):
    """Split page text, embed it once, and save each page using its URL as its source."""
    groups = []
    all_chunks = []
    seen_urls = set()
    for page in pages:
        url = page["url"]
        if url in seen_urls:
            continue
        seen_urls.add(url)
        chunks = []
        for text in chunk_text(page["text"], chunk_size=800, overlap=100):
            if text.strip():
                chunks.append({"text": text})
        if chunks:
            groups.append({"url": url, "chunks": chunks})
            all_chunks.extend(chunks)
    if not all_chunks:
        raise ValueError("No website text to index. The database was not changed.")

    # Both sources must use the same text-to-numbers model.
    stored_model = (collection.metadata or {}).get("embedding_model")
    if collection.count() and stored_model != EMBEDDING_MODEL:
        raise ValueError("Rebuild the existing index with the configured embedding model first.")

    embeddings = embed_chunks(all_chunks)
    position = 0
    results = []
    for group in groups:
        count = len(group["chunks"])
        page_vectors = embeddings[position:position + count]
        store_chunks(collection, group["chunks"], page_vectors,
                     group["url"], EMBEDDING_MODEL, source_type="Website")
        position += count
        results.append({"url": group["url"], "chunks": count})
    return results


def main():
    """Download a limited set of pages, save an inspection copy, then index their text."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-pages", type=int, default=5)
    parser.add_argument("--url", default="https://www.zaio.io/")
    parser.add_argument("--db-path", type=Path, default=DB_PATH)
    parser.add_argument("--snapshot", type=Path, default=REPO_ROOT / "data/website_pages.json")
    args = parser.parse_args()
    print("Reading ZAIO website pages...", flush=True)
    report = crawl_site(args.url, max_pages=args.max_pages)
    if not report["pages"]:
        parser.exit(1, "No pages were read; the database was not changed.\n")
    report["fetched_at"] = datetime.now(timezone.utc).isoformat()
    args.snapshot.parent.mkdir(parents=True, exist_ok=True)
    args.snapshot.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved cleaned pages to {args.snapshot}", flush=True)

    results = index_pages(report["pages"], get_collection(args.db_path))
    total = 0
    for result in results:
        total += result["chunks"]
        print(f"Saved {result['chunks']} website chunks: {result['url']}")
    print(f"Indexed {len(results)} pages with {total} chunks. Other sources were kept.")
    for error in report["errors"]:
        print(f"Skipped {error['url']}: {error['error']}")


if __name__ == "__main__":
    main()
