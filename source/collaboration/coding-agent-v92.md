# Seth Code v92: cheaper observation tracking

Avoid generating a full Git diff for every read/list/search operation. Reset repeated-observation tracking after edit/test attempts and model timeouts, allowing recovery after the context is shortened. Final patch hashing and test-to-patch binding remain unchanged. Added three regression cases. The local activation channel must still validate runtime compatibility; coding-agent integration and live Ollama performance are not verified by that smoke test. No changes to sandbox permissions, mailbox execution, or original repository protection.
