# Backend API handoff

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

The first similarity call attempts a local load. Missing files, import or encoding errors leave TF-IDF active until restart. Cache entries are per process. Set cache size to zero to disable retention. Check semantic evidence for the actual model version. The evaluation fixtures run with TF-IDF. Provider doubles test batching and failure handling only.

Optional English NER uses the installed en_core_web_sm package or SPACY_MODEL_PATH pointing at an unpacked local spaCy model directory. Missing models leave regex and lexicon extraction active.
