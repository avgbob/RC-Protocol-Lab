# UPSTREAM_MOD4_CENSUS (branch research/upstream-mod4-census-20261217)

Comprehensive upstream MultiProtocol investigation of the frozen F35 mod-4 traversal selector. It builds on research/CROSS_FAMILY_MOD4_VALIDATION (branched from its head fcd42fb). All earlier directories are untouched.

Deliverables (this directory):
- UPSTREAM_PROTOCOL_CENSUS.csv: every current and deleted protocol file, with automated features and a manual family class
- UPSTREAM_HISTORY_SEARCH_LOG.md: coverage, method, retrieval failures, unresolved references
- ALL_RELEVANT_UPSTREAM_REFERENCES.csv: exact commits, issues, comments and PRs
- NEWLY_RECOVERED_PRIMARY_CAPTURES/: in_family_stock (re-analysed stock logs), user_own_f35_public_attachments (recovered from PR #1231 / #1196), contributor_code (previously unrecovered #944 attachments plus #1004/#1018), out_of_family_stock
- RAW_CAPTURE_SHA256SUMS.txt
- ALL_FACTORY_TRAVERSAL_CONSTRAINTS.csv; data/raw_phase3_timing_tables.csv; data/reconstructed_constraints_from_timing.json
- FROZEN_MOD4_UPSTREAM_VALIDATION.csv
- MULTIPROTOCOL_RUNTIME_TRAVERSAL_AUDIT.md
- DOCUMENTED_RECEIVER_TOLERANCE.md
- PROTOCOL_FAMILY_APPLICABILITY_MATRIX.csv
- VERIFIED_COUNTEREXAMPLES.md
- NEXT_COMMUNITY_VALIDATION_TARGETS.md
- PASCAL_UPSTREAM_FINDINGS.md: executive synthesis

Scripts (scripts/), to be run from this directory in this order:
1. census_scan.py <upstream_clone> origin/master > data/census_raw.json
2. reconstruct_traversal.py (uses xn297dump_order_parser.py)
3. build_tables.py
4. build_refs_matrix.py
5. look_elsewhere_selector_check.py

Provenance: provenance/attachment_fetch_log_381.json (every attachment URL, SHA-256, size), provenance/attachments_by_issue.json, provenance/github_issue_pr_comment_corpus_snapshot_20261217.json.gz (issues, PRs, comments and review comments as fetched 2026-12-17 via the GitHub REST API), and provenance/SOURCE_PROVENANCE.md.
