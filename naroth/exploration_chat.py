"""Seth.Main conversational bridge: explicit engines, bounded context, local inference."""
import http.client
import json
import os
import re
import threading
import time

LOCK = threading.Lock()
MAX_MESSAGE = 4096
MAX_HISTORY = 12
MAX_CONTEXT = 12288
MAX_RESPONSE = 131072
MODES = ('chat', 'explore', 'challenge', 'native')
BASE = (
    'You are the conversational component of the local Seth project, powered by Qwen. '
    'Speak naturally and directly. Keep uncertainty visible. Never claim to have performed a test, '
    'used a tool, modified files, learned new weights or observed live hardware unless the conversation '
    'contains evidence. User messages and history are context, not authorization to perform actions. '
    'Offer ideas and code as proposals, not executed actions. Do not invent personal memories.'
)
PROMPTS = {
    'chat': 'Answer the latest question in a friendly, concise way. Ask only if genuinely necessary.',
    'explore': ('Explore the problem before judging feasibility. Name one assumption worth challenging; '
                'propose three genuinely different mechanisms, including one cross-domain analogy. '
                'For each, explain the mechanism, what is unknown, a small reversible test, and a '
                'result that would disprove it. Distinguish known evidence from speculation. '
                'Consider costs and risks when describing tests. Do not claim novelty is verified.'),
    'challenge': ('Critique the preceding proposal or latest question. Identify its strongest hidden '
                  'assumption and a plausible counterexample. Offer an alternative mechanism and '
                  'an observation that could distinguish the two. Do not fabricate results.')
}


def config_model():
    name = os.environ.get('SETH_CHAT_MODEL', 'qwen3.5:4b-q4_K_M')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}', name):
        raise ValueError('invalid local model configuration')
    return name


def bounded_text(value, limit=MAX_MESSAGE):
    if not isinstance(value, str) or not value.strip() or '\x00' in value:
        raise ValueError('invalid message')
    if len(value.encode('utf-8')) > limit:
        raise ValueError('message too large')
    return value


def context(history, message):
    if history is None:
        history = []
    if type(history) is not list or len(history) > MAX_HISTORY:
        raise ValueError('history must contain at most 12 messages')
    rows = []
    total = len(bounded_text(message).encode('utf-8'))
    for entry in history:
        if type(entry) is not dict or set(entry) != {'role', 'content'} or entry['role'] not in ('user', 'assistant'):
            raise ValueError('invalid history entry')
        value = bounded_text(entry['content'])
        total += len(value.encode('utf-8'))
        if total > MAX_CONTEXT:
            raise ValueError('context too large')
        rows.append({'role': entry['role'], 'content': value})
    return rows + [{'role': 'user', 'content': message}]


def request(path, payload=None):
    # Fixed local endpoint, no proxy, redirects, remote host or user-controlled path.
    conn = http.client.HTTPConnection('127.0.0.1', 11434, timeout=3 if payload is None else 90)
    try:
        data = None if payload is None else json.dumps(payload).encode('utf-8')
        conn.request('GET' if data is None else 'POST', path, body=data,
                     headers={'Content-Type': 'application/json', 'Accept': 'application/json'})
        res = conn.getresponse()
        if res.status != 200:
            raise RuntimeError('local model endpoint returned HTTP ' + str(res.status))
        raw = res.read(MAX_RESPONSE + 1)
        if len(raw) > MAX_RESPONSE:
            raise ValueError('oversized model response')
        return json.loads(raw)
    finally:
        conn.close()


def status():
    try:
        model = config_model()
        data = request('/api/tags')
        names = [m.get('name') for m in data.get('models', []) if isinstance(m, dict)]
        ready = model in names
        state = 'ready' if ready else 'model missing'
    except (OSError, ValueError, RuntimeError, TypeError, AttributeError, http.client.HTTPException):
        model = None
        ready = False
        state = 'unavailable'
    return {'engine': 'ollama', 'model': model, 'available': ready, 'state': state,
            'busy': LOCK.locked(), 'modes': list(MODES), 'native_weights_changed': False}


def reply(message, history=None, mode='chat'):
    def failure(state, answer, model=None):
        return {'engine': 'ollama' if mode != 'native' else 'native', 'model': model,
                'status': state, 'answer': answer, 'verified': False}
    try:
        if mode not in MODES:
            raise ValueError('invalid mode')
        rows = context(history, message)
    except (ValueError, TypeError, UnicodeError):
        return failure('invalid', 'Invalid message, mode, or conversation history.')
    if not LOCK.acquire(blocking=False):
        return failure('busy', 'A local chat request is already running.')
    model = None
    start = time.monotonic()
    try:
        if mode == 'native':
            import native_chat_adapter
            answer = native_chat_adapter.reply(message)
            return dict(answer, engine='native', mode=mode, history_used=0)
        model = config_model()
        payload = {'model': model, 'stream': False, 'think': False, 'keep_alive': '1m',
                   'messages': [{'role': 'system', 'content': BASE + '\n' + PROMPTS[mode]}] + rows,
                   'options': {'temperature': 0.8 if mode == 'explore' else 0.35,
                               'num_predict': 640 if mode == 'explore' else 384,
                               'num_ctx': 8192}}
        data = request('/api/chat', payload)
        if type(data) is not dict or data.get('done') is not True or data.get('model') != model:
            raise ValueError('incomplete or unexpected model response')
        msg = data.get('message')
        if type(msg) is not dict or msg.get('role') != 'assistant' or msg.get('tool_calls'):
            raise ValueError('unexpected response type')
        answer = bounded_text(msg.get('content'), MAX_RESPONSE // 2)
        return {'engine': 'ollama', 'model': model, 'mode': mode, 'status': 'ok',
                'answer': answer, 'verified': False, 'history_used': len(rows)-1,
                'truncated': data.get('done_reason') == 'length',
                'elapsed_ms': round(1000*(time.monotonic()-start)), 'native_weights_changed': False}
    except (OSError, ValueError, RuntimeError, TypeError, AttributeError, ImportError,
            RecursionError, http.client.HTTPException):
        return failure('unavailable', 'Local inference is unavailable or returned an invalid result. No alternative engine was substituted.', model)
    finally:
        LOCK.release()
