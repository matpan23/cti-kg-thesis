# Week 4 gold-set freeze decisions

## Frozen gold set

- Gold-set ID: `week4-gold25-v1`
- Source candidate selection: `week4-gold-selection-v2`
- Reports: 25
- Status: frozen after structural audit and targeted manual language/metadata review.

## G06 retained

- Gold ID: `G06`
- Report ID: `CM:2373a41ce9dd7c86d4491d978fddf887d9a1fc87`
- Decision: **KEEP**
- Note: Content is English and technically suitable. publisher_raw=Medium is retained as corpus metadata; Sebdraven is visible in the report text as author.

No retroactive corpus metadata correction is performed.

## G17 replaced

- Previous report ID: `PZ:2c659848-dde7-4e4a-9d22-9ebbe479145f`
- Replacement report ID: `AN:8e4de1d12b7d3b27bb649689bab287dcf1f5fe46`
- Replacement title: `New APT34 Malware Targets The Middle East`
- Replacement vendor: `Trend Micro`
- Stratum preserved: `B_RELATION_DENSE`
- Reason: Replace predominantly Korean-language report with an English relation-dense candidate after manual language audit.

The previous report was structurally valid but predominantly Korean-language, which would introduce an avoidable language confound into a double-annotation gold set. The replacement is English, relation-dense, within the preferred annotation-size limits, and preserves the stratum.

## Reproducibility

The frozen CSV is generated deterministically from the v2 candidate selection plus the explicit G17 replacement above. Week 3 remains the frozen evidence-graph authority; this freeze performs no graph writes and no Azure calls.
