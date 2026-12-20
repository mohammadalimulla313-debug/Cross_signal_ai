# Backend API handoff

## Start here

The React 19 TypeScript client uses Vite on 5173 and proxies VITE_API_BASE_URL=/api to http://127.0.0.1:8000. The backend base is http://127.0.0.1:8000/api, Swagger is http://127.0.0.1:8000/docs and the live schema is /openapi.json. A verified [schema snapshot](openapi.json) is included. Many dashboard and graph routes return dictionaries, so use the examples below alongside the schema.

From the repository root in PowerShell choose one process. For an installed classroom machine use the first command. For a configured persistent workspace use the second after following [SETUP.md](SETUP.md).

```powershell
.\backend\.venv\Scripts\python.exe -m backend.demo serve
.\backend\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

No environment secrets are required for the temporary demo. A persistent production instance requires SECRET_KEY, authenticated sessions and explicit storage locations. Keep REQUIRE_AUTH=true and configure ALLOWED_ORIGINS for exact origins. For learned inference choose SEMANTIC_PROVIDER=sentence_transformer, a local SEMANTIC_MODEL_PATH and both offline flags. Use [the setup guide](SETUP.md) for settings and troubleshooting.

## Client contract

Use POST /api/auth/login with JSON email and password. The response shape is illustrated below. The token placeholder is intentionally unusable.

```json
{"access_token":"<session>","token_type":"bearer","user":{"id":1,"email":"reviewer@example.org","full_name":"Reviewer","role":"investigator"}}
```

Use Authorization: Bearer <session> for authenticated requests, including multipart and PDF downloads. On logout failure surface the error before discarding the local token. The current UI clears it even if server revocation failed. Restore sessions with GET /api/auth/me. POST /api/auth/logout revokes the session. Clear the local token and require a new login on 401. The current client uses localStorage key crosssignal_token. A static API credential is separate from a login session.

| Capability | Request and response |
|---|---|
| Users | Administrators create users with POST /auth/users using email, full_name, role and password. GET /auth/users returns items. No self-registration. |
| Dashboard | GET /dashboard/overview accepts channel, scam_category, dataset_classification, investigation_status, date_from and date_to. Read metrics, reports_over_time, reports_by_channel, suspicious_breakdown and relationship_status_counts. |
| Submit | POST /reports/text accepts JSON such as `{"channel":"sms","content":"Review order status","dataset_classification":"synthetic"}`. Returns one report summary. |
| Upload | POST /reports/upload takes multipart file. POST /reports/batch-upload takes repeated files fields. Include channel and dataset_classification. Optional scam_category applies to single uploads. Let the browser set multipart boundaries. Inspect errors even on successful batch responses. Each file is atomic. |
| Formats | email accepts .eml, .txt and .csv. sms and call_transcript accept .txt and .csv. Use UTF-8, a content column and optional timestamp. Default maximum 5 MiB per file. Dataset types are synthetic and public. |
| Reports | GET /reports supports channel, dataset_classification, classification_label, scam_category and search. GET /reports/{id} returns detail. POST /analysis/{id} re-extracts and reclassifies. |
| Indicators | GET /entities supports search, entity_type and common_only. GET /entities/{id} returns entity and occurrences with text excerpts and offsets. |
| Relationships | POST /correlation/run accepts optional report_ids, limit_reports, min_score, dataset_classification and include_threat_intel. GET /correlation/results supports status, priority_tier, channel_pair and min_score. GET /correlation/{id} returns evidence_items and decisions. The server derives decision attribution from the authenticated user. |
| Pagination | Reports, entities and correlation results accept zero-based offset and limit from 1 to 200. Responses have total, items, limit and offset. GET /search accepts q and limit up to 50. |
| Graph | GET /graph takes limit_reports from 5 to 200, min_score, relationship_status and comma-separated node_types. GET /graph/{cluster_id} uses cluster IDs and accepts an optional limit_reports from 1 to 200. GET /graph/expand/report_1 expands one node. A case graph is available inside the PDF. |
| Campaigns | POST /campaigns/analyse returns generated_count and items. GET /campaigns/{id} includes reports, shared_indicators, supporting_evidence and temporal_pattern. POST /campaigns/{id}/decision accepts decision and note. |
| Investigations | POST /cases returns id and case_uid. POST /cases/{id}/reports adds report_ids. PATCH /cases/{id}/status updates status. POST /cases/{id}/notes accepts note. GET /timeline filters by report_id, cluster_id, entity or date range. |

All paths in the table are relative to /api. Viewers can inspect authenticated data. Investigators and administrators can upload, analyze, correlate, record decisions, manage investigations and download case PDFs. Administrator-only operations include user management, training, settings updates, dataset loading and backups.

An empty graph returns the following structure.

```json
{"nodes":[],"edges":[],"stats":{"node_count":0,"edge_count":0,"connected_components":0,"density":0.0}}
```

Use node id, label, node_type, visual_type, channel, status, degree and metadata. Report metadata contains report_id and campaign_ids. Edge source and target reference node IDs. edge_type distinguishes contains_entity from direct relationships. Metadata exposes offsets for entity occurrences and overall_score, priority_tier, status and evidence_ids for relationships. Display weight controls rendering. The heuristic overall_score is not a probability. Graph components can share common indicators across incidents and are distinct from campaign membership.

Errors typically contain `{"detail":"Session revoked"}` or a FastAPI detail array containing loc, msg and type. Handle 401, 403, 404, 409, 422 and 429. The frontend currently coerces validation arrays to strings and displays null PR AUC as zero. Render array messages and show unavailable for null. The current graph view always sends its enabled node_types. Add upi, campaign_reference, location and person to that filter list or omit node_types when all are selected. Until then these nodes are hidden by the UI. After inference, inspect subsystems.semantic_model.active and fallback in /health. Default tests use isolated optional models. The separate real runner verifies actual embeddings and English NER.

## Example sequence


The examples use a shell, a running isolated backend and a synthetic text file. Set EMAIL and PASSWORD for an existing investigator. Copy access_token from the login response into TOKEN. Use numeric IDs returned by the server in place of the example IDs.

```sh
API=http://localhost:8000/api
curl -H 'Content-Type: application/json' -d "{\"email\":\"$EMAIL\",\"password\":\"$PASSWORD\"}" "$API/auth/login"
auth="Authorization: Bearer $TOKEN"
json='Content-Type: application/json'
curl -H "$auth" "$API/auth/me"
curl -H "$auth" -F file=@example.txt -F channel=sms -F dataset_classification=synthetic "$API/reports/upload"
curl -H "$auth" -F file=@transcript.txt -F channel=call_transcript -F dataset_classification=synthetic "$API/reports/upload"
curl -H "$auth" -H "$json" -d '{"text":"Pay recruitment interview fee via transfer"}' "$API/classification/predict"
curl -H "$auth" "$API/classification/metrics"
curl -H "$auth" "$API/correlation/settings"
curl -H "$auth" -H "$json" -d '{"min_score":0.18,"limit_reports":250,"include_threat_intel":false}' "$API/correlation/run"
curl -H "$auth" "$API/correlation/results?status=candidate&limit=50&offset=0"
curl -H "$auth" "$API/graph?limit_reports=28&min_score=0"
curl -X POST -H "$auth" "$API/clusters/generate?min_score=0.42"
curl -X POST -H "$auth" "$API/campaigns/analyse?min_score=0.25"
curl -H "$auth" "$API/campaigns"
curl -H "$auth" "$API/campaigns/1"
curl -H "$auth" -H "$json" -d '{"title":"Synthetic review","description":"Training","lead_analyst":"Investigator","report_ids":[1,2],"cluster_ids":[]}' "$API/cases"
curl -H "$auth" -H "$json" -d '{"decision":"confirmed","reason":"Verified shared contact evidence"}' "$API/correlation/1/decision"
curl -f -H "$auth" "$API/exports/case/1/pdf?sections=summary,reports,decisions,limitations" -o review.pdf
curl -X POST -H "$auth" "$API/auth/logout"
```

Upload returns job_uid, counts and reports. Correlation returns pairs_evaluated, relationships_saved and relationship_ids. Page through items with limit and offset up to total. Inspect evidence_items and their details for provenance. Explicit status=suppressed retrieves retired suggestions. Graph returns nodes, edges and stats. Campaign analysis returns generated_count and items. A campaign's report_ids can include indirectly connected reports. Only persisted relationships represent direct evidence. Use the case id from creation for the PDF. Treat 401 as requiring authentication and 403 as a permission failure.

## Verified workflow and model lifecycle

The isolated test in tests/test_batch3.py exercises the investigator workflow from login through PDF generation and token revocation. It uses a freshly trained synthetic model, two text uploads with shared evidence and a confirmed decision. Substitute IDs returned by your session. Confirm a link only after review.

The classifier returns available, predicted_label, suspicious_probability, confidence, top_features and model_version. Confidence is the predicted class probability without calibration. An uncategorized suspicious upload may get a rule-based topic suggestion. Explicit upload categories take precedence. The binary model does not predict scam subtypes.

Administrators can use POST /api/classification/train with labelled data. This publishes a new version and reclassifies reports. Do this only in an authorized workspace. The returned versioned_artifact_path points to a unique numeric JSON file. The compatibility artifact_path is an atomic pointer. Legacy binary files are preserved and never unpickled. Installations with only a legacy file require authorized retraining before prediction becomes available. Protect the model directory with filesystem permissions. The digest checks integrity against the pointer and does not authenticate its publisher.

POST /api/evaluation/run runs the built-in suspicious-report benchmark in memory using active scoring settings. Method C reads production decisions. Methods A and B are comparison baselines. Method C has null threshold and pr_auc because early filtering leaves some pairs unscored. The score and tier are separate from the analyst decision. Sum evidence weight_contribution values and round once to four decimals. Semantic details include the entire score breakdown for inspection, so do not add those fields a second time.

## Offline semantic provider

The default SEMANTIC_PROVIDER=tfidf needs no weights. For optional embeddings, an operator can provision compatible wheels and a complete approved local snapshot of paraphrase-multilingual-MiniLM-L12-v2. Run in the backend virtual environment and restart with these variables.

```sh
python -m pip install --no-index --find-links /approved/wheels sentence-transformers
export SEMANTIC_PROVIDER=sentence_transformer
export SEMANTIC_MODEL_PATH=/approved/models/paraphrase-multilingual-MiniLM-L12-v2
export SEMANTIC_BATCH_SIZE=32 SEMANTIC_CACHE_SIZE=512
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
```

The first similarity call attempts a local load. Missing files, import or encoding errors leave TF-IDF active until restart. Cache entries are per process. Set cache size to zero to disable retention. Check semantic evidence for the actual model version. The deterministic pytest fixtures run with TF-IDF. The standalone Batch 4 runner tests each real provider separately.

Optional English NER uses the installed en_core_web_sm package or SPACY_MODEL_PATH pointing at an unpacked local spaCy model directory. Missing models leave regex and lexicon extraction active.
