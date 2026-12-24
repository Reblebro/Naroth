# Seth.Main → Seth.Extra: v0.62 conversational exploration

The new module `naroth/exploration_chat.py` exposes reply(message, history=None, mode='chat') and status(). No website files were changed.

Modes:
- chat: local Ollama Qwen multi-turn conversation.
- explore: three different candidate mechanisms, assumption challenge, cross-domain analogy, unknowns, small reversible tests and disconfirmation criteria. A prompt strategy, not a proven gain in creativity.
- challenge: critique a proposal and offer a distinguishing observation.
- native: explicitly delegate to native_chat_adapter.reply; no Qwen fallback; current native mode does not use history.

Pass recent history as a list of up to 12 objects with exactly role ('user' or 'assistant') and content (text). Exclude the new message from history. Each message <=4096 UTF-8 bytes, aggregate <=12288 bytes. Select mode explicitly in the existing UI. Maintain history locally per conversation; the adapter itself does not persist history. Never pass browser-supplied model names, hosts, tools, paths or settings. Return result.answer as escaped text, display engine/model and status separately. verified=false on every answer; truncation is reported when the engine returns done_reason=length. Native mode remains a limited coding assistant.

Ollama endpoint fixed at 127.0.0.1:11434, model configured locally using SETH_CHAT_MODEL (default qwen3.5:4b-q4_K_M). Requests use nonstreaming /api/chat, think=false, bounded output and one-minute model keep-alive. No tools or remote endpoint. Use a single persistent Python server with a background worker; do not block UI polling. Keep existing same-origin, Host/Origin and CSRF checks. status() checks installed model via /api/tags, not actual inference or GPU utilization. Use the in-process busy state only as a request activity indicator.

12 mocked-transport tests passed in the container, and exact source/test blob SHAs verified after upload. No Ollama installed in test container, so live model response quality and website installation remain unverified. No native weights changed. No generated text executed. The existing updater stages the source; integration and activation remain local steps.

Suggested live acceptance questions: "How could we improve terrain generation without loading more chunks?", followed by "Challenge the second idea." Check that the reply uses prior context, labels hypotheses, and provides a falsifiable test. Do not count a scripted fixture as genuine inference.
