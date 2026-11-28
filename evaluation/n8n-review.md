# n8n end-to-end verification

Three real POST requests were sent to the n8n Cloud test webhook. Each passed through
the protected Python API and Gemini and returned HTTP 200 to the caller.

| Category | Question | Verified answer | Returned source |
|---|---|---|---|
| Handbook | Minimum internet speed? | 10 Mbps download; 3 Mbps upload | Student Handbook - Page 5 |
| Website | Which two cities have ZAIO campuses? | Cape Town and Durban | https://www.zaio.io/about |
| Unavailable | Cafeteria lunch menu for next Tuesday? | I could not find that information in the available knowledge base. | null |

The handbook values were checked against PDF page 5. The website city names were
checked against the saved About page. These are three connection checks, not the
full multi-source assignment evaluation. Real responses and timestamps are retained
in n8n-results.json. The n8n editor also showed successful workflow execution.

The workflow is unpublished and was tested using its Test URL. It requires a running
API, active temporary tunnel, and configured Header Auth credential. Neither access-key
value is included in the exported workflow.
