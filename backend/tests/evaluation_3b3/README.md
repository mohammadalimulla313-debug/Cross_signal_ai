# CrossSignal AI 3B.3A — frozen Indian synthetic report corpus

Version 3B.3A-1.0, created 2026-12-20. All narratives are fictional and were written for this corpus. No real incidents, account holders, personal details, credentials or live services were used. The files contain no predictions.

## Files and isolation

- `reports.csv` contains an opaque join key, channel, timestamp with IST offset and original content. Use a CSV reader with UTF-8 and newline="" because emails may contain quoted line breaks. Preserve IDs as strings, including leading zeros.
- Keep `report_id` in an external crosswalk. Only channel, report_timestamp and original_content are report inputs. Use uniform synthetic metadata if needed. Never use group or topic names in filenames, prompts, record order or source metadata.
- `membership.csv` is a private answer key for validation. A blank campaign_id denotes an independent legitimate event. The scenario field represents a broad topic shared across classes.
- `ground_truth.csv` is the private pair answer key. Each lexicographically ordered pair appears once. A 1 means the two records have the same nonempty campaign ID. A 0 covers every other case, including two empty memberships. Keep both answer keys out of ingestion and feature generation.
- `manifest.json` pins the three UTF-8 LF CSVs by SHA-256. Local Git attributes preserve line endings.

## Design

Thirty fictional incidents were defined first, each with three accounts of the same operation. Membership follows the authored incident even when a report omits the contact detail or repeats a misleading detail shared by another incident. Thirty independent legitimate events provide comparisons in the same settings.

Each topic has three campaigns (nine associated messages) and three legitimate messages, one legitimate message per channel. Topics are banking and KYC (ekyc), UPI (upi), recruitment and internships (jobs), courier and customs (courier), government benefits (subsidy), investments (investment), instant credit (loan), legal notices (legal), scholarships (study) and retail refunds (refund).

Each channel has 30 campaign and 10 standalone reports. E = email, S = SMS, C = call transcript. There are 18 ESC campaigns, one each of EES, SSE, EEC, CCE, SSC and CCS, and two each of EEE, SSS and CCC. Each trio contributes three positive pairs. The full 120 choose 2 universe has 7,140 pairs, 90 positive and 7,050 negative. This includes 66 cross-channel and 24 same-channel positives.

The authorship order was scrambled before assigning random 64-bit hexadecimal IDs and random dates and minutes from 1–10 November 2025, 07:00–21:59 IST. A common sampling window was used for both classes without group-dependent spacing. Campaign keys are separate random 40-bit values prefixed with g. The construction used Python 3.13 random.Random with seed 3332026. To reproduce the final order, sort records by their opaque IDs, then call random.Random(3332026).shuffle(rows) once on that list with a fresh generator. The seed reproduces ordering, not the hand-authored narratives. Timestamps are observation times and do not imply a sequence of campaign stages.

## Deliberate ambiguity and safety

- chitbox.invalid represents a shared public document host. Mixer returns, salary advances and a legitimate solar consultation use different paths. A shared host alone does not imply the same campaign.
- Neelbaag Bank, MarigoldCart and NilaPankh recur across independent campaigns and legitimate messages. PipalChhat branding spans separate programmes. SiltPeepal, LakeFlute, KiteMango, HillThread and LanternOar names also cross class boundaries.
- Routine wording about fees, delays, appointments, applications and credits overlaps intentionally. Some stories rely on the same unusual narrative alone, such as the video hearing over a prison SIM or plantation buyback messaging. Other stories share only partial contact evidence.
- Phone-shaped examples use an invalid all-zero leading block. All synthetic network and payment addresses use the reserved .invalid suffix. These strings are inert examples. Do not contact them. Locations and public services provide context without identifying individuals.
- Human review covered invented identities and contacts. The validator checks long numbers, hostname suffixes, opaque IDs, printable text and prior fixture overlap. It reads the four older evaluation sources as syntax trees without executing them. It checks exact normalised messages, six-word runs, hostnames, phone strings and selected code shapes. Automated checks cannot prove absence of semantic similarity or detect every kind of personal data.

## Verification and reproduction

From the repository root run:

```text
python backend/tests/evaluation_3b3/validate_dataset.py
```

Use Python 3.13 and the standard library. The default command is read-only. It checks structure and the seeded order, rebuilds the sorted pair labels from membership in memory, compares every row and the serialised bytes, then verifies the manifest. The prior fixture source files must be present. The original creation used --freeze once. It refuses to overwrite an existing manifest. Preserve this version unchanged and use a separate version for any corrections.

The sample is deliberately balanced by topic and channel, mostly English with a small number of Roman-script Hinglish messages. Call reports are written recollections, not recordings. Synthetic identifiers, invented brands, a short date window and fixed three-report clusters limit representativeness. Pair observations share reports and are statistically dependent. No claim about real-world prevalence or model quality follows from this corpus.
