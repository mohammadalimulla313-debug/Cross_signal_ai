# CrossSignal backend setup

## Local Windows environment

Run PowerShell from the cloned repository root. The verified interpreter was 64-bit CPython 3.11.9. The following installation steps are for a fresh clone and an approved package source. Skip them for the existing environment. Direct versions from the working environment are in constraints-tested.txt. This is not a complete transitive lockfile.

```powershell
py -3.11 -m venv backend\.venv
$py = '.\backend\.venv\Scripts\python.exe'
& $py -m pip install -r backend\requirements.txt -c backend\constraints-tested.txt
& $py -m pip check
if (!(Test-Path backend\.env)) { Copy-Item backend\.env.example backend\.env }
```

Before starting, review backend/.env. Its relative paths assume the repository root. Use an empty dedicated SQLite file and separate writable storage. Never point a rehearsal at live data. For a temporary classroom environment use [DEMO_GUIDE.md](DEMO_GUIDE.md) instead. No local .env file is required by the demo.

### NLP

The default word/character TF-IDF mode requires no model download. Regex and lexicon extraction work without a spaCy pipeline. For optional learned inference on a fresh machine, obtain approved CPU wheels, including a compatible en_core_web_sm wheel, and a complete local sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 snapshot. Keep weights outside Git. The tested versions include PyTorch 2.16.0 CPU, spaCy 3.8.18 and en_core_web_sm 3.8.0. Use only trusted, read-only model sources.

```powershell
$wheels = Join-Path $HOME 'approved\wheels'
& $py -m pip install --no-index --find-links $wheels -c backend\constraints-tested.txt -r backend\requirements-nlp.txt 'en-core-web-sm==3.8.0'
& $py -m pip check
```

For an existing installation configure the current process, without installing anything.

```powershell
$py = '.\backend\.venv\Scripts\python.exe'
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
$env:SEMANTIC_PROVIDER = 'sentence_transformer'
if (!$env:SEMANTIC_MODEL_PATH) {
    $env:SEMANTIC_MODEL_PATH = Join-Path $HOME 'CrossSignalModels\multilingual-MiniLM'
}
& $py -m backend.tests.evaluation_batch2.run_real sentence_transformer --probe
```

The probe requires actual 384-dimensional CPU embeddings and spaCy. The application prioritizes SEMANTIC_MODEL_PATH, then the above home directory. SPACY_MODEL_PATH may point to an unpacked pipeline with config.cfg. Otherwise the installed English package is used. Set SEMANTIC_PROVIDER to tfidf, sentence_transformer or hybrid. Hybrid retrieves the maximum of the lexical and embedding similarities. Batches default to 32 and the per-process cache holds 512 unique texts. Zero disables retention. On failure check GET /api/health under subsystems.semantic_model after a correlation. A degraded state identifies fallback. Restart after correcting configuration. The fast pytest suite deliberately isolates both models.

## Startup and login

Use a stable random secret per deployment. For a new local development environment the following creates one for the current shell if needed. Configure a persistent secret in a secret manager for repeated sessions. Never print or commit it.

```powershell
if (!$env:SECRET_KEY) { $env:SECRET_KEY = & $py -c "import secrets; print(secrets.token_urlsafe(48))" }
& $py -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

The service initializes schema and default detection rules on startup. Automatic dataset loading is disabled by default. Use BOOTSTRAP_WORKSPACE only in an empty, disposable development environment. Development user seeding uses the repository's pre-existing test identities. Do not expose that environment. Production and demo skip these accounts. The classroom mode supplies an ephemeral investigator instead. Login uses /api/auth/login. See [API_HANDOFF.md](API_HANDOFF.md) and http://127.0.0.1:8000/docs. The UI runs separately on port 5173.

```powershell
& $py -m backend.demo verify
& $py -m backend.demo serve
```

### Verification

Run each command from the root. The default suite blocks external network and isolates storage. For determinism run it in a development shell without production credentials or production storage configuration. Use a separate interpreter for each real-model evaluation. The runner always sets offline flags, disables threat intelligence, creates temporary workspaces and checks the actual provider and all saved score sums. These commands refresh only the corresponding Batch 4 output directory. Archive that directory first if preserving a particular timed run.

```powershell
& $py -m pytest -q backend\tests
& $py backend\tests\evaluation_3b3\validate_dataset.py
& $py backend\tests\evaluation_batch2\validate.py
foreach ($provider in 'tfidf','sentence_transformer','hybrid') {
    & $py -m backend.tests.evaluation_batch2.run_real $provider
    if ($LASTEXITCODE) { throw "Evaluation failed for $provider" }
}
```

### Troubleshooting and deployment

- If loopback traffic is denied, run `& $py -m backend.demo verify-asgi` to test the ASGI workflow and a separate Uvicorn listener. Browser operation requires permitted local HTTP. A port conflict can be addressed with `--port` on serve and a matching frontend URL.
- Use UTF-8 source files for multilingual input. A question mark submitted in place of a Hindi letter cannot be recovered. The probe uses UTF-8 literals.
- If the classifier is unavailable, check MODEL_DIR and its versioned JSON pointer. Training requires diverse, explicitly labelled templates and administrator authorization. Never train against live data as a startup check. Binary model confidence is uncalibrated. Topic suggestions use rules.
- For production set ENVIRONMENT=production, REQUIRE_AUTH=true, SEED_DEVELOPMENT_USERS=false and BOOTSTRAP_WORKSPACE=false. Supply a stable SECRET_KEY of at least 32 random characters. Use a fresh database without development accounts. Provision the first administrator through a controlled offline database initialization with the project password hash function. Subsequent user creation requires an administrator. There is no public signup.
- Set explicit absolute DATABASE_URL, MODEL_DIR, BACKUP_DIR, UPLOAD_DIR and EXPORT_DIR. Restrict filesystem access, back up SQLite and test restore. Keep API_AUTH_TOKEN and URLHAUS_API_KEY empty for session-only, offline operation. Restrict ALLOWED_ORIGINS to exact UI origins. Use TLS at a trusted reverse proxy, request-size limits, restricted logs and no reload/debug mode. Protect Swagger and health metadata at the perimeter.
- Start with one process. SQLite writes, process-local sessions of loaded models, local rate counters, dense pairwise similarity and the per-process embedding cache limit scaling. Review shared storage and database concurrency before adding workers. The measured peak working set with MiniLM was about 1.3 GiB for this benchmark. Collect service logs from stdout/stderr. Never log request bodies, secrets or bearer tokens.
