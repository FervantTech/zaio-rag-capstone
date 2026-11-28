# RAG workflow for n8n

Status: imported, configured, and verified end-to-end in n8n Cloud test mode.
Three real requests passed through Receive Question -> Ask RAG API -> Return Answer.
The workflow remains unpublished; no production webhook is enabled.
See ../evaluation/n8n-results.json for actual answers and sources.

## What the nodes do

1. Receive Question accepts a POST request with a JSON question.
2. Ask RAG API sends that question to Python using a private Header Auth credential.
3. Return Answer returns the API's JSON body and HTTP status to the caller.

The Webhook receives the request. Respond to Webhook sends the final answer back.
Service errors retain an error status and are not presented as missing knowledge.

## Repeat the demonstration test

1. Keep the Python API running locally and the temporary Cloudflare tunnel connected.
2. In n8n, choose Execute workflow to listen for a test webhook call.
3. In another PowerShell terminal, run:

```powershell
$body = @{ question = "What is the minimum internet speed requirement?" } | ConvertTo-Json
Invoke-RestMethod -Uri "https://fervantech.app.n8n.cloud/webhook-test/zaio-rag-ask" -Method Post -ContentType "application/json" -Body $body | ConvertTo-Json
```

The test webhook must be listening each time. To test again, choose Execute workflow
again before sending another request. A successful response includes answer and source.
Publishing would enable the Production URL; it is not necessary for the recorded test.

## Starting again after closing the programs

Run these in separate PowerShell terminals from the repository root:

```powershell
.\.venv\Scripts\python.exe -m uvicorn src.api:app --host 127.0.0.1 --port 8000
```

```powershell
& "C:\Program Files (x86)\cloudflared\cloudflared.exe" --no-autoupdate tunnel --url http://127.0.0.1:8000 --protocol http2
```

Do not start duplicate processes if they are already running. A new quick tunnel
gets a new URL. Update both the Ask RAG API URL (ending in /ask) and the credential's
Allowed Domains field when that happens. The current tunnel address in this export
is temporary, not a deployed permanent service. Stop the tunnel when no longer needed.

## Import on a different account or computer

Import zaio-rag-assistant.json as a new workflow. Configure a reachable API URL and
select or create your own Header Auth credential. Exported credential references do
not transfer the credential's secret. Set its header Name to X-RAG-API-Key and Value
to the RAG_API_TOKEN configured privately in the Python project's .env. Restrict its
Allowed Domains to your API's actual hostname. Never paste the Gemini key here.

For n8n Cloud, 127.0.0.1 refers to the cloud machine, not your computer. The temporary
tunnel connects cloud n8n to this computer's API. A hosted API is another option.

## Credentials and testing

The export contains no Gemini or RAG access-key values. Gemini stays in local .env.
POST /ask requires the matching header when RAG_API_TOKEN is set. Missing or wrong
keys return 401 before retrieval or model requests. These checks have local unit tests.
The API and tunnel were started in the background during setup; their logs are in
outputs/, which is ignored by Git. The three successful n8n tests cover a handbook
answer, a website answer, and the exact required unavailable response.

## Documentation

- https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.webhook/
- https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.httprequest/
- https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.respondtowebhook/
- https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/
