# Batch 4 CPU evaluation

Commands and environment are in [SETUP](../../../SETUP.md). Each provider ran in a separate offline process using a fresh temporary SQLite database per corpus. The 36-pair and three smaller fixtures are scored only on nominated pairs. The two populations include all unordered pairs. The independent corpus was frozen in Batch 2 and reused for final evaluation only. No post-evaluation tuning was performed.

All three modes use the same regex, lexicon, English spaCy NER, contextual corroboration and production scoring settings. Hybrid takes the larger of lexical and embedding cosine before the common gates. A match never adds both scores. The hybrid probe reports the combined value. Historical Batch 3 used regex and lexicon without spaCy. Compare providers within Batch 4.

## Direct predictions

|Provider|Dataset|TP|TN|FP|FN|Precision %|Candidate recall %|Final recall %|F1 %|Accuracy %|Balanced %|MCC|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|tfidf|original|17|18|0|1|100.00|94.44|94.44|97.14|97.22|97.22|0.9459|
|tfidf|corroboration|5|6|0|1|100.00|83.33|83.33|90.91|91.67|91.67|0.8452|
|tfidf|semantic|5|4|2|1|71.43|100.00|83.33|76.92|75.00|75.00|0.5071|
|tfidf|references|5|6|0|1|100.00|83.33|83.33|90.91|91.67|91.67|0.8452|
|tfidf|existing|33|7050|0|57|100.00|63.33|36.67|53.66|99.20|68.33|0.6031|
|tfidf|independent|53|15974|1|82|98.15|54.07|39.26|56.08|99.48|69.63|0.6191|
|sentence_transformer|original|17|18|0|1|100.00|100.00|94.44|97.14|97.22|97.22|0.9459|
|sentence_transformer|corroboration|5|6|0|1|100.00|83.33|83.33|90.91|91.67|91.67|0.8452|
|sentence_transformer|semantic|5|4|2|1|71.43|100.00|83.33|76.92|75.00|75.00|0.5071|
|sentence_transformer|references|5|6|0|1|100.00|83.33|83.33|90.91|91.67|91.67|0.8452|
|sentence_transformer|existing|33|7050|0|57|100.00|94.44|36.67|53.66|99.20|68.33|0.6031|
|sentence_transformer|independent|53|15974|1|82|98.15|86.67|39.26|56.08|99.48|69.63|0.6191|
|hybrid|original|17|18|0|1|100.00|100.00|94.44|97.14|97.22|97.22|0.9459|
|hybrid|corroboration|5|6|0|1|100.00|83.33|83.33|90.91|91.67|91.67|0.8452|
|hybrid|semantic|5|4|2|1|71.43|100.00|83.33|76.92|75.00|75.00|0.5071|
|hybrid|references|5|6|0|1|100.00|83.33|83.33|90.91|91.67|91.67|0.8452|
|hybrid|existing|33|7050|0|57|100.00|94.44|36.67|53.66|99.20|68.33|0.6031|
|hybrid|independent|53|15974|1|82|98.15|86.67|39.26|56.08|99.48|69.63|0.6191|

## Campaigns

|Provider|Corpus|Total|Three links|At least two|One|Zero|Complete inferred|Mixed direct components|Mixed inferred groups|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
|tfidf|existing|30|7|7|12|11|7|0|0|
|tfidf|independent|45|15|15|8|22|15|1|0|
|sentence_transformer|existing|30|7|7|12|11|7|0|0|
|sentence_transformer|independent|45|15|15|8|22|15|1|0|
|hybrid|existing|30|7|7|12|11|7|0|0|
|hybrid|independent|45|15|15|8|22|15|1|0|

The direct graph includes a mixed component on the independent population. Conservative campaign grouping did not merge those incidents. Full recovery counts three true links. Inferred groups come directly from campaign analysis. They never supply direct predictions.

## Runtime

|Provider|Corpus|Prediction seconds|Correlation seconds|Correlation SELECTs|Campaign SELECTs|All measured SELECTs|Peak process MiB|
|---|---|---:|---:|---:|---:|---:|---:|
|tfidf|original|3.381|0.301|8|7|297|429.9|
|tfidf|corroboration|1.164|0.335|8|7|113|430.0|
|tfidf|semantic|0.908|0.120|8|7|105|430.1|
|tfidf|references|0.836|0.108|8|7|106|431.4|
|tfidf|existing|5.226|0.663|8|7|465|442.8|
|tfidf|independent|5.680|1.171|8|7|628|451.8|
|sentence_transformer|original|3.817|1.141|8|7|297|1297.8|
|sentence_transformer|corroboration|1.058|0.388|8|7|113|1297.8|
|sentence_transformer|semantic|1.113|0.386|8|7|105|1297.8|
|sentence_transformer|references|1.010|0.344|8|7|106|1297.8|
|sentence_transformer|existing|7.367|3.644|8|7|465|1316.4|
|sentence_transformer|independent|6.880|3.397|8|7|628|1323.4|
|hybrid|original|4.700|1.363|8|7|297|1298.6|
|hybrid|corroboration|1.224|0.427|8|7|113|1298.6|
|hybrid|semantic|1.121|0.407|8|7|105|1298.6|
|hybrid|references|1.067|0.332|8|7|106|1298.6|
|hybrid|existing|8.524|3.888|8|7|465|1316.9|
|hybrid|independent|7.876|3.300|8|7|628|1328.7|

Single instrumented runs on a shared CPU. Prediction includes ingestion, correlation, campaign generation and export, excluding the initial model probe and offline metrics. Peak working set is cumulative within a provider process, not incremental model size. The shared harness retains the field name pytest_peak_working_set_bytes for compatibility. The standalone runner does not use pytest doubles.

Each provider directory includes provider.json for initialization timings and verification, metrics.csv for channel and language slices, metrics.json for aggregates, and separate predictions, inferred groups and metadata per dataset. Candidate recall counts true links reaching scoring. Language slices overlap and include pairs with either endpoint in the language. Only the 180-report corpus has language labels and all its positive links are cross-channel. Undefined rates are blank or null. The experiments are synthetic. Retrieval improvements did not translate into the targeted final recall.
