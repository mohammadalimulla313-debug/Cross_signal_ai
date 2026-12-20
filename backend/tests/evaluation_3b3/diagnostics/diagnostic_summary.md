# 3B.3C | Why 75 links were missed

The scoring configuration was never reached for 74 misses. The remaining miss scored 0.1912 but failed corroboration. None of the 75 had a shared eligible entity. All 15 true positives shared a mailbox and derived domain. Even the largest semantic score among the 15 true positives (0.3144) was below 0.35. Those links depended on the entity route.

## Reproduction and evidence boundaries

From the repository root run these in separate processes with the backend environment.

```powershell
backend/.venv/Scripts/python backend/tests/evaluation_3b3/validate_dataset.py
backend/.venv/Scripts/python backend/tests/evaluation_3b3/diagnostics/analyze.py
backend/.venv/Scripts/python backend/tests/evaluation_3b3/validate_dataset.py
```

The script regenerates the six diagnostic CSVs only. This review is hand-written. It reads saved 3B.3B predictions, campaign recovery and frozen CSVs. It uses the production text extractor in memory with spaCy disabled as in 3B.3B. No database, model training, external service, production correlation run or prediction rewrite is involved. All nine original result files retained identical SHA-256 hashes. The three source hashes matched the frozen manifest. Individual entity lists are re-extracted, not stored historical snapshots. Every normalized intersection matched the historical shared-entity field on all 7,140 pairs. The CSVs retain source IDs, original text, channel alignment, absolute timestamp gaps in minutes, stage, available scores and production rejection reason. Extracted arrays contain type, original span, normalized value and extraction method. Blank scores were never calculated.

## Primary diagnosis

|Code|Primary cause|Pairs|Interpretation|
|---|---|---:|---|
|A|Phone extraction|13|5+5 grouping missed on at least one side|
|B|Phone normalization|0|A separate probe demonstrates a latent mismatch|
|C|URL/domain extraction|0|Secondary for 13 host pairs assigned J or H|
|D|URL/domain normalization|0|No case with both full spans extracted and solely normalization to blame|
|E|Reference extraction|10|Context and separator gaps|
|F|Semantic paraphrase|27|Inferred from narrative review and low lexical similarity|
|G|English/Hinglish|10|Possible language contribution, no causal language experiment|
|H|Corroboration|1|Insufficient distinctive text after scoring|
|I|Candidate restriction|0|Immediate gate for 74, recorded as secondary|
|J|Synthetic format compatibility|12|Bare reserved host, plus another secondary case in H|
|K|Insufficient observable evidence|2|Reviewer judged incident fragments too weak|
|L|Other|0|No residual cases|
|Total||75||

The single primary label identifies the most specific supported explanation, not a proven counterfactual. The one post-score rejection takes precedence. For prefilter misses use observable extraction gaps first (phone grouping, reserved host, reference), then code switching, then fragmentary evidence or paraphrase. The 36 A/E/H/J cases have demonstrable processing mechanisms. The 39 F/G/K cases have a confirmed prefilter rejection but an inferred deeper explanation. Secondary codes overlap. Dummy digits alone did not cause the phone failure. No production rule was fitted to these labels.

## Extraction coverage and synthetic compatibility

The 50 isolated probes check the entire intended span and expected type. A partial span is a failure even when the extractor emits something. The probes are paired examples, not population coverage rates.

- Indian-shaped numbers and leading-zero controls each passed 4/8. Compact and 3+3+4 worked with and without +91. Spaced and hyphenated 5+5 failed in both groups. Of 13 affected pairs, eight had one detected phone and five had neither. Nine differ in country-prefix presentation. A compact local value becomes nanp: followed by ten digits, whereas the international value keeps +91. This would still obstruct matching after a grouping-only repair. Dummy numbers do not establish subscriber validity.
- Full HTTPS URLs passed 6/6. Bare hosts and unschemed paths each passed 1/6, each with two additional truncated spans. A subdomain of example.org lost its first label and lab.example.co.in became example.co. Simple .in and .invalid forms were missed. The reserved suffix explains the specific corpus failure, while the .in, .co.in and subdomain controls show a broader structural problem. No domain lookup was performed.
- Mailboxes passed 2/2. Neither UPI-style probe produced a typed payment identifier. The dotted surrogate became email plus domain and the suffixless handle produced no entity. No missed pair can be credited to that capability from these probes alone.
- Three of seven contexts produced a reference (reference, application ID, quote). Quote is only an instruction. Slip, manifest, consignment and token failed. Three of five separator variants worked (hyphen, underscore and en dash). Slash and space failed. In the corpus, two courier codes account for six misses, a slash-delimited subsidy token for three and an instruction versus travel slip for one. A recurring rent descriptor is not assumed to be a unique identifier.

## Offline candidate experiment

Use the saved four-decimal semantic score OR shared eligible normalized evidence, excluding dates and amounts and requiring an explicit label on at least one side of any shared reference. The baseline reproduced the exact 19 scored pair IDs. Reduction is one minus candidates divided by 7,140. Work counts entries into downstream scoring relative to 19, not CPU cost. All pairs already require semantic comparison.

|Gate|Retained|True|Unrelated|Candidate recall|Reduction|Extra|Work multiple|
|---|---:|---:|---:|---:|---:|---:|---:|
|0.35|19|16|3|17.78%|99.734%|0|1.00|
|0.30|22|19|3|21.11%|99.692%|3|1.16|
|0.25|27|23|4|25.56%|99.622%|8|1.42|
|0.20|32|26|6|28.89%|99.552%|13|1.68|
|0.15|49|36|13|40.00%|99.314%|30|2.58|
|0.10|115|62|53|68.89%|98.389%|96|6.05|

Final recall was 15/90, or 16.67%. No new downstream decisions were simulated. The current text-only branch still requires an ordered seven-content-word phrase. A lower gate does not bypass it. No deployment cutoff is selected.

|Population|N|Min|Q1|Median|Q3|P90|Max|Mean|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|Related|90|.0024|.0827|.1280|.2079|.2880|.3684|.1493|
|Unrelated|7050|0|.0086|.0172|.0291|.0497|.2679|.0227|
|TP|15|.1899|.2146|.2584|.3035|.3111|.3144|.2555|
|FN|75|.0024|.0673|.1145|.1596|.2484|.3684|.1281|

## Narrative review

All 75 pairs depict the same authored incident in nonidentical messages. Manual review identified 72 substantive paraphrases, including 57 with changed terminology. Three pairs provided fragmentary overlap, one of which also had a visible phone. Thirty had at least one message of 12 whitespace tokens or fewer. Fourteen included Roman-script Hindi mixed with English, of which four also had host or reference failures. These are reviewer annotations, not frozen language labels. Forty-nine lacked a shared visible phone, host or mailbox. Ten of those still shared a structured reference. None of the 75 had shared extracted technical evidence. Tags in analyze.py use the ordered AB, AC, BC pairs from the existing campaign file. Counts are descriptive and non-additive.

An English sentence encoder could retrieve reformulations such as apron badge versus airport pass. A multilingual encoder would need explicit validation on transliterated Hindi. Neither establishes campaign identity from a generic fee request. Similar legitimate templates, brief fragments and radically different descriptions remain difficult. Embeddings alone cannot restore dropped identifiers or satisfy downstream independent corroboration. No encoder was installed or tested.

## Three incorrect edges

The same provider appeared visibly in five reports (4.17%) and as an extracted domain in three (2.50%). Only the three scheme-bearing URLs yielded that host. Their paths were /r/shift, /r/jar and /r/consult. None shared a full URL. A legitimate consultation joined two unrelated campaigns. The host was absent from public-host and shortener recognition. Canonical deduplication avoided a duplicate URL/host match, but the single matching domain still provided exact 0.60 and rarity 0.716. Those are two score components from one source, not independent evidence. Together they contributed 0.37352, above 0.18 before text or time. Final scores were 0.4904, 0.4386 and 0.4291.

Keep host and resource identity separate. Assess tenancy using cross-report path diversity, unrelated tenant markers and service metadata where available. Treat ambiguous shared hosts with divergent paths as weak unless an independent contact or distinctive script supports them. Preserve same-resource matches and legitimate single-operator hosts that use several routes. Avoid treating every path difference as proof of unrelatedness. Preserve meaningful queries. Better URL extraction can expose additional spurious host matches, so evaluate both changes together.

## Campaign recovery

campaign_failure_analysis.csv lists all 30 campaigns. AB, AC and BC refer to report order in its reports column. TP records the observed shared entities. Other cells give the primary code and visible anchor or narrative status. The theme column captures the common narrative. Only three campaigns are complete. Six have one edge and 21 none. No campaign has exactly two correct edges, so no missing edge is currently supported by a two-hop within-campaign path.

Ten missed trios have a visible key across all three reports (four phone, three host, three reference). These warrant direct comparison, subject to context and host specificity. Twelve have one direct anchor or observed edge and an unanchored third report. Five rely on narrative review alone. A graph cannot create the absent second edge. An independently verified second edge could support indirect grouping, never automatic confirmation of the third link. The false-positive triangle demonstrates why raw graph closure is unsafe.

## Priorities for later work

Paths below are relative to backend/app/services. Counts describe exposure, not expected gains. The same cases can appear in several rows. Test changes on new blinded inputs with realistic negative controls and a separately frozen acceptance set.

|Order|Observed problem and reach|Confidence / complexity|Likely files|Risk and required regressions|
|---|---|---|---|---|
|1|Indian 5+5 phone parsing, 13 misses across five campaigns, nine with prefix differences|High / medium|entity_extractor.py, entity_normalizer.py|False joins on unrelated national numbers or account IDs. Test compact, 5+5, +91, local with explicit region, ambiguous region, other countries, invalid ranges, OTPs, overlapping amounts, offsets and historical keys.|
|2|Shared-host identity, all three false positives, plus 13 missed host pairs exposed by broader parsing|High for observed cases / medium-high|correlation_engine.py, entity_normalizer.py|Splitting real multi-route campaigns. Test different tenants, same resource, meaningful queries, dedicated rare domains, public providers, corroboration and graph contamination.|
|3|Bare multi-label host and resource extraction, 13 misses including one H|High / medium|entity_extractor.py, entity_normalizer.py|Partial domains, email overlap, punctuation and over-linking. Test scheme parity, .in, nested suffixes, reserved controls, paths, deduplication and distinct-report frequency. Gate release on priority 2.|
|4|Reference context and separators, 10 misses across four campaigns|High on extraction / medium|entity_extractor.py, entity_normalizer.py, correlation_engine.py|Generic administrative tokens. Test novel labels, slash and space variants, distinct references, common codes, authentication contexts, provenance and suppression.|
|5|Narrative retrieval and downstream corroboration, 39 without phone/host/reference, including ten G|Moderate / high|semantic_similarity.py, correlation_engine.py|Template collisions, multilingual noise and cost. Test masked anchors, paraphrases, code switching, short text, same-template negatives, candidate volume and final precision separately.|
|6|Typed payment identifiers, zero confirmed misses, two failed type probes|High on probes, unknown prevalence / medium|entity_extractor.py, entity_normalizer.py, correlation_engine.py|Email and handle ambiguity. Test payment context, merchant reuse, mailbox controls and provider-only collisions.|
|7|Graph-assisted review, 12 trios with a single anchor, zero currently closable misses|Low for added recovery / high|cluster_service.py, graph_builder.py|False bridging. Test chains, disconnected nodes, legitimate bystanders, rejected links and provenance before exposing indirect suggestions.|

Start with region-aware phone parsing and normalization as one change. Require a reliable regional basis for local conversion. Do not assign a country globally, accept invalid ranges for benchmark gain, or silently rewrite existing entity identities. Decide how to audit re-extraction and collisions before touching historical data. No fixes were implemented.
