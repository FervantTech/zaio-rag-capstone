# ZAIO RAG Capstone

Repository: https://github.com/FervantTech/zaio-rag-capstone

A learner project that answers questions using the Student Handbook PDF and public
ZAIO website pages. Python retrieves saved passages, Gemini writes an answer from
those passages, and the API returns the answer with handbook pages or website URLs.

When evidence is missing, the answer is exactly:

> I could not find that information in the available knowledge base.

## How it works

1. Read the handbook and crawl a limited number of ZAIO webpages.
2. Clean webpage text, excluding navigation, headers, footers, scripts, hidden text,
   and the homepage's sample student dashboard.
3. Split text into chunks of up to 800 characters with 100 characters of overlap.
4. Use Sentence Transformers to generate local embeddings.
5. Save both sources in the same ChromaDB collection, with source metadata.
6. Embed a question and search both sources. Include each match's following chunk
   when available, plus handbook cover context, to avoid cutting off a split answer.
7. For broad course-list questions, include the saved programme directory. Ask Gemini
   to answer using only supplied context and supporting quotes.
8. Verify each quote against its exact retrieved passage before returning sources.

## Project layout

```text
src/
  read_pdf.py           PDF extraction, chunking, embeddings, and PDF indexing
  read_website.py       Website cleaning and bounded same-site crawling
  index_website.py      Website chunking, embeddings, and storage
  vector_store.py       Shared ChromaDB storage and vector search
  search.py             Terminal retrieval preview
  rag.py                Context retrieval, Gemini answers, and citation checks
  api.py                POST /ask, input validation, and access-key checks
tests/                  Local unit tests with temporary data and mocked model calls
evaluation/             Questions, real responses, reviews, and local test output
evaluation/history/     Earlier handbook-only results and first-pass attempts
n8n/                    Tested workflow export and connection instructions
data/                   Local handbook (ignored) and saved public website snapshot
evaluate.py             Live multi-source evaluation runner
requirements.txt        Pinned Python dependencies
pyproject.toml          Project metadata and dependencies
.env.example            Configuration names, without real keys
```

## Setup

Use Python 3.11 or newer. This working environment was tested with Python 3.14.
From the repository root in Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Copy the example configuration only on a fresh checkout; keep an existing .env.
Enter your own Gemini key privately in .env. GEMINI_MODEL selects the model; the
recorded runs used gemini-3.5-flash-lite. Access depends on your Google project and
quota. This application does not enable billing. Keep keys out of Git and recordings.

RAG_API_TOKEN is a separate shared access key for the Python API. Set a long random
value before connecting through the internet. Configure the same value as an n8n
Header Auth credential named X-RAG-API-Key. Do not use your Gemini key for that header.
When RAG_API_TOKEN is empty, local development requests do not require this header.

On macOS/Linux, create the environment with python3 -m venv .venv and use
.venv/bin/python instead of .\.venv\Scripts\python.exe in the commands below.

## Build the knowledge base

Put the supplied Student Handbook at data/Handbook.pdf. It is an assignment input
and is ignored by Git; ensure the assessor can obtain it through the permitted
assignment materials or an appropriate submission attachment.

```powershell
.\.venv\Scripts\python.exe src\read_pdf.py --pdf "data/Handbook.pdf"
.\.venv\Scripts\python.exe -m src.index_website --max-pages 3
```

The first embedding run downloads sentence-transformers/all-MiniLM-L6-v2. Embeddings
then run locally on CPU, with 384 numbers per chunk. Gemini is used only to generate
answers. Both sources use the same embedding model and chroma_db/pdf_chunks collection.

Each chunk stores its text, vector, original source identifier, and source_type:
Handbook or Website. Handbook records keep their original PDF page_number; website
records keep their url. Reindexing one source removes its outdated chunks and keeps
other sources. A bounded crawl updates only visited pages; it does not delete pages
that were outside that run's page limit. The cleaned pages and crawl errors are saved
in data/website_pages.json with a fetch timestamp so extraction can be inspected.

The crawler stays on zaio.io/www.zaio.io, avoids duplicate URL variations and downloads,
checks robots.txt, pauses between requests, and stops at its page limit. This initial
version reads HTML returned by the server; it does not execute browser JavaScript.
It currently indexes the homepage, programmes page, and About page. Increase the
page limit deliberately if more website coverage is needed, then rerun evaluation.

Stop the API before rebuilding the index. Updates are made in batches rather than
an atomic production deployment. Do not change the embedding model without rebuilding
all indexed content consistently.

## Run and use the API

```powershell
.\.venv\Scripts\python.exe -m uvicorn src.api:app --host 127.0.0.1 --port 8000
```

Leave that terminal open. Visit http://127.0.0.1:8000/docs for the built-in API testing
page. Expand POST /ask, choose Try it out, enter a JSON question and, if configured,
the X-RAG-API-Key header. Select Execute.

```json
{"question": "What is the minimum internet speed requirement?"}
```

An actual handbook response from testing:

```json
{"answer": "The recommended minimum internet speeds are 10 Mbps for download and 3 Mbps for upload.", "source": "Student Handbook - Page 5"}
```

Website responses return the supporting URL, for example https://www.zaio.io/about.
If several sources support an answer, the source string joins their labels with
semicolons. PDF numbers refer to positions in the PDF, not printed page labels.
Unavailable answers return the exact refusal above and a null source.

In a second PowerShell terminal, this example reads the local API access key without
printing it, then sends a JSON question:

```powershell
$token = .\.venv\Scripts\python.exe -c "from src.api import get_api_token; print(get_api_token())"
$headers = @{}
if ($token) { $headers['X-RAG-API-Key'] = $token }
$body = @{ question = "What is the minimum internet speed requirement?" } | ConvertTo-Json
Invoke-RestMethod -Uri "http://127.0.0.1:8000/ask" -Method Post -Headers $headers -ContentType "application/json" -Body $body | ConvertTo-Json
```

For a retrieval-only preview that does not call Gemini:

```powershell
.\.venv\Scripts\python.exe src\search.py "What courses does ZAIO offer?"
```

API responses distinguish invalid input (422), missing/wrong configured access key
(401), missing setup (503), upstream model failures (502), and unexpected internal
errors (500). Model failures are not disguised as missing knowledge. GET /health
checks the running process only; it does not test Gemini or index readiness.

## n8n integration

Import n8n/zaio-rag-assistant.json into n8n. It contains:

**Receive Question -> Ask RAG API -> Return Answer**

The workflow was tested in n8n Cloud test mode with three real requests: handbook,
website, and unavailable information. It is unpublished. See n8n/README.md for exact
repeat-test commands, importing credentials, starting the local API and temporary
Cloudflare connection, and updating the URL after the tunnel restarts.

Cloudflare is an optional development connection, not part of RAG itself. Cloud n8n
cannot reach this computer using 127.0.0.1. A hosted API or n8n running on the same
computer are alternatives. The export contains credential references, not their
secret values. Configure your own matching access key after importing elsewhere.

## Tests and evaluation

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe evaluate.py
```

The unit tests do not make Gemini calls. The evaluation runner does: it asks twelve
questions (five handbook, five website, two unavailable), pauses between requests,
and saves every actual answer, returned source, and retrieved source locations in
evaluation/results.json. Requests go through the FastAPI application in-process
with its real retrieval and Gemini code. A wrapper observes context without replacing
model responses. API errors stop the run, while results already received remain saved.

Read evaluation/review.md for verified outcomes and limitations. The first complete run had 10 passes, one partial answer, and one false abstention.
After four targeted retests, the latest answers meet all twelve expected outcomes;
this is not a fresh full run after the final code change. There are 47 passing unit
tests. Existing results are archived before a new run. Original failed attempts and targeted retests are
retained; a later successful answer does not erase an earlier failure. Results depend
on the indexed snapshot, retrieval configuration, model behaviour, and project quota.

Additional evidence:

- evaluation/unit-test-results.json: actual unit-test output.
- evaluation/n8n-results.json and n8n-review.md: three real end-to-end workflow checks.
- evaluation/multisource-smoke-results.json: initial three API connection checks.
- evaluation/history/: earlier handbook-only evidence and multi-source first pass.

## Limits and submission

Vector search covers a few passages rather than the entire knowledge base per question.
Adding neighbouring chunks helps split answers but does not guarantee complete retrieval.
Quote validation confirms that supporting text exists in the cited passage; it does
not mathematically prove every generated claim follows from that quote. Review answers,
especially broad lists, conflicting source facts, and content not crawled yet.

Submit source code, requirements.txt, pyproject.toml, README, tests, reviewed results,
and the n8n workflow export/instructions in the requested Git repository. Include the
required 5-10 minute Loom link after recording it. Loom preparation/recording is still
pending and will be done after the project review.

Keep .env, .venv, model caches, generated database, outputs, and tunnel logs out of Git.
Do not show credentials while recording. The temporary tunnel URL is not a permanent
deployment and stops working when its process ends. The source repository is public on GitHub. Assignment submission and the Loom recording remain separate steps.
