## jcodemunch-mcp (v1.108.531)

Use jcodemunch-mcp tools where an index is the cheaper route: references, impact, call hierarchy, and symbol lookup in a large repository. On a small repository the built-in Grep/Read/Glob are usually cheaper for finding and reading code.

### Quick start
1. `list_repos` — check if the project is indexed.
   If not: `index_folder` (local) or `index_repo` (GitHub URL).
2. `search_symbols` — find functions/classes by name or description.
3. `get_context_bundle` — symbol source + imports in one call.
4. `search_text` — full-text/regex search for literals and comments.

### All tools
**Indexing:** `index_repo`, `index_folder`, `summarize_repo`, `index_file`, `index_dependency`
**Discovery:** `list_repos`, `resolve_repo`, `suggest_queries`, `get_repo_outline`, `get_file_tree`, `get_file_outline`
**Search & Retrieval:** `search_symbols`, `get_symbol_source`, `get_context_bundle`, `get_file_content`, `search_text`, `search_columns`, `get_ranked_context`, `assemble_task_context`
**Relationships:** `find_importers`, `find_references`, `check_references`, `get_dependency_graph`, `get_class_hierarchy`, `get_related_symbols`, `get_call_hierarchy`, `find_implementations`
**Impact & Safety:** `get_blast_radius`, `check_rename_safe`, `check_delete_safe`, `check_edit_safe`, `get_impact_preview`, `get_changed_symbols`, `plan_refactoring`, `get_symbol_provenance`, `get_pr_risk_profile`, `get_endpoint_impact`
**Architecture:** `get_dependency_cycles`, `get_coupling_metrics`, `get_layer_violations`, `get_extraction_candidates`, `get_cross_repo_map`, `get_tectonic_map`, `get_signal_chains`, `render_diagram`, `get_project_intel`, `list_workspaces`, `get_group_contracts`, `get_decorator_census`, `get_architecture_metrics`
**Quality & Metrics:** `get_symbol_complexity`, `get_churn_rate`, `get_delivery_metrics`, `get_parity_map`, `get_hotspots`, `get_repo_health`, `diff_health_radar`, `get_file_risk`, `get_symbol_importance`, `get_repo_map`, `find_similar_symbols`, `find_dead_code`, `get_dead_code_v2`, `get_untested_symbols`, `search_ast`, `winnow_symbols`
**Diffs & Embeddings:** `get_symbol_diff`, `embed_repo`
**Session-Aware Routing:** `plan_turn`, `get_session_context`, `get_session_snapshot`, `register_edit`, `digest`, `finalize_handoff`
**Utilities:** `get_session_stats`, `analyze_perf`, `tune_weights`, `check_embedding_drift`, `invalidate_cache`, `audit_agent_config`, `suggest_corrections`, `get_watch_status`
**Runtime Trace Ingest & Analytics:** `import_runtime_signal`, `get_runtime_coverage`, `find_hot_paths`, `find_unused_paths`, `get_redaction_log`
**Runtime Tier Switching:** `set_tool_tier`
**Self-Guide:** `jcodemunch_guide`

The built-in tools stay the right choice for a file you are about to edit.
