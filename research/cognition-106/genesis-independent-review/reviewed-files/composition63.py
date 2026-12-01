"""Deterministic compiler for explicitly parenthesized arithmetic descriptions.
Not a neural model. No generated Python is executed.
"""
import ast
import keyword
import re

PHRASES = {
    '+': ('sum of', 'total of', 'combined value of'),
    '-': ('difference of', 'subtraction of', 'first minus second of'),
    '*': ('product of', 'multiplication of', 'first times second of'),
    'max': ('maximum of', 'larger of', 'greater of'),
    'min': ('minimum of', 'smaller of', 'lesser of'),
}
PREFIXES = tuple((phrase + ' (', op) for op, phrases in PHRASES.items() for phrase in phrases)
HEADER = re.compile(r'# ([^\r\n]{1,512})\ndef ([A-Za-z_][A-Za-z_0-9]*)\(([^\r\n()]*)\):\n    return \Z', re.ASCII)
NAME = re.compile(r'[A-Za-z_][A-Za-z_0-9]*', re.ASCII)


def suggest(prompt):
    """Return a code suggestion for the exact grammar, or None for unsupported requests."""
    if not isinstance(prompt, str) or len(prompt) > 1024:
        return None
    match = HEADER.fullmatch(prompt)
    if not match:
        return None
    text, fn, args = match.groups()
    params = [s.strip() for s in args.split(',')]
    if ((keyword.iskeyword(fn) or fn in {'min', 'max'}) or not 1 <= len(params) <= 6 or len(set(params)) != len(params)
            or any(not NAME.fullmatch(p) or keyword.iskeyword(p) or p in {'min', 'max'} for p in params)):
        return None
    i = 0
    count = 0
    def consume(token):
        nonlocal i
        if not text.startswith(token, i):
            raise ValueError('unexpected grammar')
        i += len(token)
    def parse(depth):
        nonlocal i, count
        count += 1
        if depth > 8 or count > 63:
            raise ValueError('tree bound')
        for prefix, op in PREFIXES:
            if text.startswith(prefix, i):
                consume(prefix)
                left = parse(depth + 1)
                consume(') and (')
                right = parse(depth + 1)
                consume(')')
                return f'{op}({left}, {right})' if op in ('min', 'max') else f'({left} {op} {right})'
        m = NAME.match(text, i)
        if not m or m.group() not in params:
            raise ValueError('unknown operand')
        i = m.end()
        return m.group()
    try:
        out = parse(0)
        if i != len(text):
            return None
        out = ast.unparse(ast.parse(out, mode='eval'))
        compile(prompt + out, '<arithmetic-suggestion>', 'exec', dont_inherit=True)
        return out
    except (ValueError, SyntaxError, RecursionError):
        return None
