"""Bounded diagnostic assessment of selected report summaries, not a language model."""
import re


def assess(project, status, summary=None, scale_head=None):
    s = summary if isinstance(summary, dict) else {}
    kinds = s.get('kinds', {})
    kinds = kinds if isinstance(kinds, dict) else {}
    def number(v):
        return v if type(v) is int and 0 <= v <= 2**31-1 else None
    def count(k):
        return number(kinds.get(k)) or 0
    def result(level, finding, evidence, question):
        return dict(engine='project-review-v1', priority=level, finding=finding,
                    evidence=evidence, evidence_needed=question)
    if status != 'ok':
        return result('blocked', 'I cannot assess this project from the current report.',
                      'Selected report is missing or unavailable.', 'A readable, current project summary.')
    if project == 'anubis':
        fault = number(s.get('low_address_faults')) or 0
        missing, methods, exceptions = count('missing_dependency'), count('unimplemented'), count('exception')
        evidence = f'{fault} low-address faults; {missing} missing dependencies; {methods} unimplemented methods; {exceptions} exceptions.'
        if fault or count('signal'):
            frames = number(s.get('native_frame_count'))
            return result('investigate', 'A reported native fault is the highest-priority diagnostic lead. Missing APIs may be separate defects; the counts do not establish causation.', evidence + (' No native stack frames were parsed.' if frames == 0 else ''), 'A symbolized fault trace and matching source revision; verify whether the fault terminated execution.')
        if missing or methods or exceptions:
            return result('investigate', 'The compatibility layer reports unresolved dependencies or APIs. Their runtime impact is not yet established.', evidence, 'Method or class identifiers and a matching source revision.')
        return result('unverified', 'No recognized fault or compatibility event in these categories establishes neither a clean run nor correctness.', evidence, 'A completed runtime test with its outcome.')
    if project == 'scale-build':
        code = number(s.get('reported_exit_code'))
        errors = count('error') + count('fatal error') + count('linker')
        head = s.get('head')
        same = ((bool(isinstance(head, str) and isinstance(scale_head, str) and re.fullmatch('[0-9a-f]{40}|[0-9a-f]{64}', head) and re.fullmatch('[0-9a-f]{40}|[0-9a-f]{64}', scale_head))) and (head == scale_head))
        different = ((bool(isinstance(head, str) and isinstance(scale_head, str) and re.fullmatch('[0-9a-f]{40}|[0-9a-f]{64}', head) and re.fullmatch('[0-9a-f]{40}|[0-9a-f]{64}', scale_head))) and (head != scale_head))
        revision = ' Local HEAD reports differ.' if different else (' Local HEAD reports agree; this is not proof of the compiled revision.' if same else ' Revision correspondence is unverified.')
        evidence = f'Caller-reported exit code: {code if code is not None else "unknown"}; {errors} recognized error/linker lines.' + revision
        if code not in (None, 0) or errors:
            return result('investigate', 'The build evidence indicates a failure or error diagnostics. Exact compiler causes remain unverified.', evidence, 'Compiler messages tied to the source revision actually built.')
        if code == 0:
            return result('unverified', 'A successful exit was reported, but gameplay and compiled source identity are not established.', evidence, 'A revision-bound build and gameplay smoke-test result.')
        return result('unverified', 'The build outcome is unknown.', evidence, 'A verified build exit status and revision.')
    if project == 'scale':
        head = s.get('head')
        evidence = 'Local HEAD: ' + head[:12] if isinstance(head, str) and re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}', head) else 'No valid local revision supplied.'
        return result('unverified', 'I can identify the local source revision, but cannot establish that GitHub or the running executable matches it.', evidence, 'Remote revision comparison and revision-bound build evidence.')
    return result('unverified', 'No assessment available.', 'Unknown report type.', 'A supported project report.')
