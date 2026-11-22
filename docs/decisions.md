# Design decisions

1. **Metrics first:** define each denominator and treatment of unanswered tickets before styling the UI.
2. **Read-only queries:** the API opens the dataset in SQLite read-only mode. Generation is a separate explicit command and never overwrites data.
3. **Cohort vs snapshot:** the period is based on creation date, and status is current. This distinction is shown in documentation so a chart does not imply historical snapshots that do not exist.
4. **No chart library:** a small accessible SVG line and CSS distribution bars suffice. Adding a visualization dependency would not improve this scope.
5. **No production auth in demo:** keep the API bound locally and document the boundary honestly. Real customer data would require dedicated access controls, privacy review and a deployment architecture.

## v1: real imports and unambiguous temporal metrics

The original demo contained fabricated rejected/duplicate counters. Imports now create real ingestion metadata, fingerprints and sanitized error summaries under a single write transaction. Duplicate ticket IDs are counted but never updated in place, preserving provenance. The read-only API allows a separate import operator from an analytics consumer.

A resolution-date time series is not the same thing as a status cohort. They now have separate SQL queries and an explicit frontend toggle. The difference is intentional and documented rather than hidden behind one ambiguously labeled chart.

## v1.1 RC1: boundaries

Snapshots capture current measures and source metadata at a specific instant. They cannot reconstruct prior statuses without a complete event model. SQLite schema upgrades are explicit to preserve a read-only API boundary.
