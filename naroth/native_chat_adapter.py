"""Local website adapter for an explicitly configured v0.59/v0.60 workshop.
No network, tool calls, generated-code execution, or automatic model activation.
"""
import argparse
import ast
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time

LIMIT = 4096
TIMEOUT = 45
LOCK = threading.Lock()
MODEL = 'seth-native-experimental'
from synthesis65 import describe, GRAMMAR
PATTERN = re.compile(r'(?:write|create|generate) (?:a )?(?:python )?function ([A-Za-z_]\w*)\(([^\r\n()]*)\) (?:that|to) ([^\r\n]{1,180})', re.I | re.ASCII)


def workshop():
    value = os.environ.get('SETH_NATIVE_CHAT_DIR')
    if not value:
        return None
    p = Path(value).expanduser()
    if not p.is_absolute() or not p.is_dir():
        return None
    required = ('launch.sh', 'run59.py', 'manifest-v59.json', 'expression59.pt', 'body59.pt', 'v54.pt', 'v55.pt')
    return p if all((p / name).is_file() for name in required) else None


def status():
    import native_reason81, language_runtime88, context_runtime89
    try: arithmetic = native_reason81.config() is not None
    except ValueError: arithmetic = False
    return {'model': MODEL, 'available': True, 'busy': LOCK.locked(),
            'arithmetic_configured': arithmetic, 'context_configured': context_runtime89.configured(),
            'dialogue_knowledge_available': True, 'neural_language_configured': language_runtime88.configured(),
            'scope': 'Native authored dialogue, optional gated neural dialogue, structured arithmetic and Python suggestions',
            'symbolic_available': True,
            'activation': 'Authored dialogue built in; neural language and workshop require explicit local configuration'}


def result(state, answer, **fields):
    return dict(model=MODEL, status=state, answer=answer, verified=False, **fields)


def workshop_env(root):
    # The local launcher needs only basic runtime settings; do not pass host secrets.
    return {'PATH': os.environ.get('PATH', os.defpath), 'HOME': '/nonexistent',
            'LANG': 'C.UTF-8', 'PYTHONDONTWRITEBYTECODE': '1',
            'SETH_NATIVE_CHAT_DIR': str(root)}


def prompt_for(message):
    # Preserve already structured prompts, including the final indentation.
    if message.startswith('# ') and '\ndef ' in message:
        return message
    if message.startswith('def '):
        return message
    m = PATTERN.fullmatch(message.strip().rstrip('.'))
    if not m:
        return None
    name, args, description = m.groups()
    body = bool(re.search(r'\b(loop|accumulator|using a for|using for|iterate)\b', description, re.I))
    return '# ' + description + '\ndef ' + name + '(' + args + '):\n' + ('' if body else '    return ')


def symbolic_for(message):
    match = PATTERN.fullmatch(message.strip().rstrip('.'))
    if match:
        name, args, description = match.groups()
        grammar = GRAMMAR.fullmatch(description.strip())
        if grammar is None or args.strip() != grammar.group('arg'):
            return None
        return describe(description, name)
    return describe(message)


def reply(message):
    try: valid = isinstance(message, str) and bool(message.strip()) and len(message.encode('utf-8')) <= LIMIT and '\x00' not in message
    except UnicodeError: valid = False
    if not valid:
        return result('invalid', 'Send a nonempty message of at most 4096 UTF-8 bytes.')
    import native_reason81, context_runtime89
    context = context_runtime89.reply(message)
    if context is not None:
        return dict(context, model=MODEL)
    arithmetic = native_reason81.reply(message)
    if arithmetic is not None:
        return dict(arithmetic, model=MODEL)
    symbolic = symbolic_for(message)
    if symbolic is not None:
        return result('suggestion', symbolic['code'], method='symbolic65',
                      neural=False, syntax_only=True, program=symbolic['program'])
    prompt = prompt_for(message)
    if prompt is None:
        import language_runtime88
        language=language_runtime88.reply(message)
        if language is not None:
            return dict(language,model=MODEL,verified=False)
        return result('unsupported', 'Native Seth does not recognize this request yet. Structured arithmetic uses Start 5. Add 2. Trace: when configured. For coding, use: write a function f(x, y) that sum of x and y. General chat can use your separately labeled Qwen model.', neural=False)
    root = workshop()
    if root is None:
        return result('unavailable', 'The native workshop is not configured on this computer.', neural=False)
    if not LOCK.acquire(blocking=False):
        return result('busy', 'Native Seth is processing another request.', neural=False)
    start = time.monotonic()
    try:
        # Fixed local launcher; message is one argument, never shell syntax.
        proc = subprocess.run(['/bin/bash', str(root / 'launch.sh'), prompt], cwd=root,
                              capture_output=True, text=True, timeout=TIMEOUT, check=True,
                              env=workshop_env(root))
        if len(proc.stdout.encode()) > 32768 or not proc.stdout.startswith(prompt + '\n'):
            raise ValueError('invalid workshop output')
        data = json.loads(proc.stdout[len(prompt)+1:])
        if type(data) is not dict:
            raise ValueError('invalid result')
        completion = data.get('completion')
        if not isinstance(completion, str) or not completion.strip():
            return result('abstained', 'Native Seth could not produce a supported code suggestion.', neural=None)
        if len(completion.encode()) > 4096:
            raise ValueError('oversized completion')
        answer = prompt + completion
        compile(ast.parse(answer), '<seth-suggestion>', 'exec', dont_inherit=True)
        method = str(data.get('method', 'native workshop'))[:100]
        return result('suggestion', answer, method=method,
                      neural=True if method in {'body59', 'expression59'} else None,
                      elapsed_ms=round(1000*(time.monotonic()-start)), syntax_only=True)
    except subprocess.TimeoutExpired:
        return result('timeout', 'Native Seth exceeded the local inference time limit.')
    except (OSError, ValueError, SyntaxError, TypeError, RecursionError, subprocess.SubprocessError):
        return result('error', 'Native inference failed. Check the configured workshop and Python/PyTorch environment.')
    finally:
        LOCK.release()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--status', action='store_true')
    a = p.parse_args()
    if a.status:
        data = status()
    else:
        raw = sys.stdin.buffer.read(LIMIT * 2 + 1)
        try:
            if len(raw) > LIMIT * 2:
                raise ValueError('oversized input')
            req = json.loads(raw)
            data = reply(req.get('message')) if type(req) is dict else result('invalid', 'Expected a JSON object.')
        except (ValueError, UnicodeError, RecursionError):
            data = result('invalid', 'Expected a bounded JSON message.')
    print(json.dumps(data, ensure_ascii=False))


if __name__ == '__main__':
    main()
