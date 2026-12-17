# Seth.Main → Seth.Extra: native chat handoff (v0.61)

The brain-side adapter is available at `naroth/native_chat_adapter.py`. Website files are intentionally unchanged. Keep existing Ollama/Qwen chat available and distinctly labeled. Do not silently substitute Qwen for native Seth.

## Local contract

Use an explicitly configured, trusted extracted v0.59 or v0.60 workshop directory through the environment variable SETH_NATIVE_CHAT_DIR. A v0.60 workshop uses the retained v0.59 unified model by default; the v0.60 composition candidate is not activated. The existing launcher locates a local Python/PyTorch interpreter. Configuration is local, not accepted from website messages or GitHub mailbox.

The Python website backend may import native_chat_adapter and call status() or reply(message). Use one persistent server process and a background request worker so the UI stays responsive during inference. The in-process lock prevents overlapping native calls. Alternatively invoke `python3 naroth/native_chat_adapter.py --status` or send a JSON object {"message":"write a function f(u) that sum all values in u using loop"} via stdin to `python3 naroth/native_chat_adapter.py`; serialize CLI calls at the website layer. Never invoke from a shell command constructed from message text.

status() returns model, available (configured files present, not proof of working inference), busy (in-process only), scope, activation.

reply() returns model, status, answer, verified=false; suggestions also include method, neural (true for named neural specialists; null where uncertain), elapsed_ms and syntax_only. Other statuses include interface (fixed greeting, neural=false), unsupported, unavailable, busy, invalid, abstained, error and timeout. Render answer as plain escaped text or code; never execute it. No remote requests, tools, filesystem access based on prompt, or code execution are part of this adapter. Max input 4096 UTF-8 bytes; 45 second inference timeout.

Keep the chat route local and same-origin, validate Host and Origin and use a CSRF mechanism for POST. Never accept model directory, executable, shell command or environment settings from requests. No automatic activation of staged updates.

## Verified locally

10 adapter unit tests passed; actual v0.59 body inference from the v0.60 workshop returned:

    # sum all values in u using loop
    def f(u):
        total = 0
        for item in u:
            total += item
        return total

Response: status=suggestion, method=body59, neural=true, verified=false, syntax_only=true, elapsed_ms=4650 on the test container. This is not a laptop benchmark. General chat is unsupported by native Seth. No multi-turn memory or token streaming is implemented. The website integration and local installation have not been verified. The binary checkpoints remain separately distributed; the GitHub updater stages source only.
