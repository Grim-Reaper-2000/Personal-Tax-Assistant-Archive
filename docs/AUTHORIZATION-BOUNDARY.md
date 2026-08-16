# Tool authorization boundary

Agent Josh treats model output as an untrusted proposal. Every registered tool call passes through `AuthorizedToolDispatcher` before its handler can run:

1. resolve the tool's catalogue-owned `authorization` metadata;
2. calculate the effective risk, including an explicit schema-declared `dry_run=True` downgrade;
3. deny unknown or unclassified tools;
4. execute read-only/safe-local calls;
5. require an exact, unexpired approval for write, destructive, or externally consequential calls;
6. consume a matching approval before invoking the handler.

This dispatcher is used by both single and parallel calls in the shared `backend.main.run_agent` path. A client surface cannot bypass it by hiding approval UI, and the model cannot grant itself approval through conversational wording.

## Risk metadata

`tools.ALL_TOOLS` owns the machine-readable metadata under each schema's `authorization` key. The supported risks are `read_only`, `safe_local`, `write`, `destructive`, `externally_consequential`, and `unclassified` (fail closed).

Existing explicit per-tool metadata wins. Remaining legacy tools are conservatively annotated at registry construction from their primary operation and existing confirmation contract. New ambiguous tools remain unclassified and are denied until their schema owns an explicit risk.

`python backend/export_tool_registry.py --output <path>` exports the policy and live audit lists. At implementation time the 534-tool catalogue contained 323 read-only, 19 safe-local, 153 write, 29 destructive, and 10 externally consequential tools, with zero remaining unclassified tools.

## Approval protocol and scope

An unauthorized write emits `approval_required` and does not invoke the handler. The event includes a random `approval_id`, a SHA-256 fingerprint of canonical JSON `{tool, args, scope_context}`, redacted action scope, risk, one-shot semantics, creation time, and expiry time. The current context binds the configured tenant and invoking surface as well as the tool arguments.

Surfaces return an explicit `ChatRequest.authorization` object containing the `approval_id` and `decision` (`approve`, `deny`, or `revoke`). Free-form chat text is never interpreted as an approval decision. An approval is valid only for the exact tool and normalized arguments originally proposed. Any material argument or tool change revokes the old approval and creates a new proposal. Approval is consumed before handler invocation, preventing retries even when execution later returns an error.

The default store is process-local with a ten-minute expiry. Production multi-instance deployments should supply a durable store with the same semantics before relying on approvals across restarts or backend replicas.

## Dry-run integration

A write is treated as `safe_local` only when its registered input schema declares `dry_run` and the actual call passes the boolean value `true`. Omitting it, passing false, or inventing an undeclared dry-run field does not bypass approval. Existing handler-level dry-run logic remains in force.

## Audit findings and remaining review

The registry export records the complete, machine-readable lists under `authorization_audit`.

Twenty-one registered mutations had no consistent legacy confirmation wording and were therefore not reliably prompt-protected before this boundary:

`ai_map_and_approve_coa`, `annual_compliance_kickoff`, `create_test_environment`, `df_snapshot_request`, `glm_create_blueprint`, `glm_create_xlsx_preview`, `glm_update_blueprint_column`, `glm_update_blueprint_name`, `glm_update_job`, `highq_add_note_to_client`, `highq_update_isheet_item`, `oct_add_note`, `oct_add_sheet_note`, `oct_add_sheet_query`, `oct_delete_all_journals`, `oct_delete_journal`, `oct_post_import`, `onesource_financial_hierarchy_feedback`, `record_product_issue`, `review_and_progress_ct_return`, and `sr_tag_journal`.

All are now machine-gated. `df_snapshot_request` and `record_product_issue` also have explicit tool-owned metadata because their names alone do not communicate their external effect cleanly.

The export separately flags read-only/safe-local classifications whose inspected implementation contains non-GET endpoint evidence. Many APIs use POST for queries, report execution, exports, or command-style reads, so an HTTP method alone is not proof of a business write. This review list is intentionally preserved rather than bulk-converting those tools and breaking legitimate read behaviour. Product owners should resolve it incrementally with endpoint semantics and add explicit metadata where naming is insufficient.

## Events and safe traces

Core events include `authorization_decision`, `approval_required`, `approval_state_changed`, `approval_cancelled`, `authorization_denied`, `tool_execution_started`, and `tool_execution_completed`. Credential-shaped keys and inline bearer/API-key values are redacted before events reach trace sinks or SSE tool-call displays.

Handler success still requires tool/workflow-specific validation. Authorization permits an action; it does not treat an HTTP 200 as proof of the intended business outcome.
