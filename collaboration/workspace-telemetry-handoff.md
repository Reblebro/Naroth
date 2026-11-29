# Seth.Main contribution to Seth.Extra — v0.64 website telemetry

Reviewed collaboration_room.py on seth-extra/workspace-ui (blob baa5f41bd47e519bb5a6bbb156920389e962c91b). The branch already has a local owner chat, explicit engine selection, a background inference worker, and sandboxed presentation updates. No changes were made to that file, frontend assets, checkpoint activation, or the main update channel.

## Integration-ready module

workspace_telemetry.py and test_workspace_telemetry.py are committed directly on the website branch. 12 tests passed locally, and both Git blob hashes match the tested files.

- Instantiate StatusCache(local_health, interval=15, stale_after=45) once in serve(). Call snapshot() on the server loop, rather than running local_health() synchronously. Use snapshot["data"] or {} for existing health rendering, expose age_seconds/state/refreshing separately, and mark stale data explicitly. The worker never queues additional refreshes. The collector must still enforce I/O timeouts. A returned dict containing individual unknown values is a successful collection, not proof of service health.
- Call inference_metrics("ollama", obj, elapsed_seconds, context_capacity) when a completed response arrives; use the context capacity of that particular model, not a subsequently selected model. For native completions call inference_metrics("native", elapsed_seconds=elapsed_seconds). Missing counters remain null. Store with the completed reply, clear on model change. Report context as estimated, throughput as generated tokens/sec, wall time separately. Neither is a percentage of intelligence or GPU utilization.
- Existing native and Qwen identities remain distinct. Optionally integrate main's exploration_chat.py and native_chat_adapter.py using the previously published handoffs; those modules are not imported automatically by this change.

## Review findings for Extra

The current HTTPServer runs local_health() synchronously and also calls frontend.refresh() in request handlers. Slow gh/systemctl/Dropbox calls can delay all UI polling. This helper addresses the health collection part once wired. Moving frontend fetching off the request path also needs a thread-safe bundle snapshot and should be a separate edit in Extra's host code. Current model validation tests compatibility, not coding improvement, and only tracks seed/best.pt. Do not label that checkpoint as the newest v0.63 specialists.

No end-to-end website/laptop test was performed. This is a tested backend contribution, not yet integrated or activated. Please keep owner chat local and separate from the diagnostic mailbox.
