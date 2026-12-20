# CrossSignal classroom demonstration

Use PowerShell at the repository root. Close other servers on port 8000. The existing virtual environment and local model are sufficient. No application database is needed. This mode uses temporary SQLite, classifier files, uploads, exports and backups. It generates an investigator account with a random password each run. It never connects to threat intelligence.

## Preflight and initialization

```powershell
Set-Location (git rev-parse --show-toplevel)
$py = '.\backend\.venv\Scripts\python.exe'
$env:SEMANTIC_PROVIDER = 'sentence_transformer'
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
if (!$env:SEMANTIC_MODEL_PATH) {
  $env:SEMANTIC_MODEL_PATH = Join-Path $HOME 'CrossSignalModels\multilingual-MiniLM'
}
& $py -m backend.demo verify
```

This initializes a disposable rehearsal workspace and exercises the HTTP workflow, including logout and restart. Verification refreshes backend/openapi.json. Where Windows blocks client connections even to localhost, use `& $py -m backend.demo verify-asgi`. This checks the Uvicorn listener and shutdown separately, then drives the application directly through ASGI. It cannot test the browser or an HTTP connection over the blocked socket.

## Start the presentation

```powershell
& $py -m backend.demo serve
```

Serve initializes its own clean 48-report workspace. No separate seed step is required. Wait for the temporary login prompt. Keep the console private and use the displayed email and password. Sign in from the team's Vite client on port 5173. Alternatively use http://127.0.0.1:8000/docs with the [API handoff](API_HANDOFF.md). On a different port pass `--port 8010` and update the client base accordingly. The explicit fallback option is `--provider tfidf`.

1. Open the dashboard. The initial data includes 12 invented incidents and 12 unrelated notices across three channels. Inspect a report for extracted text, offsets, model version and binary risk estimate. No public data or training labels are attached to these reports.
2. Add a synthetic SMS using the text form, for example `Recruitment deposit reminder. Contact hiring@fircone.example for details.` Re-run correlation with external intelligence disabled. For a file upload use UTF-8 text or a CSV with content,timestamp columns.
3. Check health for the active provider after correlation. Open a candidate and compare the originals, normalized contacts, time evidence and weighted contributions.
4. Generate clusters and run campaign analysis. Inspect a three-channel group and its graph. An inferred campaign does not imply that every pair was accepted.
5. Create a case with the selected reports, review the evidence and confirm a supported link with a reason. Review its timeline. Download the case PDF with graph, timeline and decisions. Save the download outside the temporary workspace.
6. Log out. Stop the backend with Ctrl+C. A normal stop removes the workspace. Repeating serve creates a new isolated workspace without duplicating rows or reusing credentials.

## Verified reference run

The isolated, real-model ASGI rehearsal produced 48 classified reports, 30 candidate relationships, 10 clusters and 10 three-channel campaign suggestions. Two authored trios were not recovered as complete suggestions. These are measured observations, not preset outputs or a model accuracy estimate. The practical rehearsal also confirmed a decision, timeline, PDF, independent database reads, revoked session rejection and persistence across a second lifespan. The restricted build environment allowed Uvicorn to listen but denied loopback client connections with Windows error 10013. Run the HTTP rehearsal on the presentation machine.
