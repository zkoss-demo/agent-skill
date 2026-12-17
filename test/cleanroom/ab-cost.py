#!/usr/bin/env python3
"""Where a writer run's money went: one column per run, one row per kind of context.

    python3 test/cleanroom/ab-cost.py <sandbox>.out/transcript.jsonl... [--calls]

--calls also prints, per run, every API call: tokens written to and read from the
cache, output tokens, what entered the context before the call and what it asked for.

Model of the bill. Prices are Sonnet 5.5 list prices fitted to the totals of 12 runs
(exact to 1e-5 USD): cache write (1-hour) 4, cache read 0.1, output 10 USD per million
tokens. Every API call re-reads the whole context, so a chunk of N tokens that enters
before call i of n costs N * (write + read * (n - i)): written once, read by every later
call. That chunk is call i's cache_creation count, charged to whatever came in since the
previous call (tool results, or the opening prompt and system prompt; several results
share it by their size). The output of a
call is charged to the tool calls it asked for. stream-json events carry partial output
counts, so the run's output total is spread over calls by the size of what each wrote.
"""
import json
import os
import re
import sys
from collections import defaultdict

WRITE, READ, OUTPUT, INPUT = 4e-6, 0.1e-6, 10e-6, 2e-6
SKILL_SCRIPTS = {'preview-zul.py', 'validate-zul.py', 'inspect-project.py', 'detect-pattern.py',
                 'check-extraction.py'}
BUCKETS = [
    ('base context (system prompt, BRIEF)', lambda k: k.startswith('opening') or k == 'Read project file'),
    ('skill instructions (SKILL.md, references, assets)',
     lambda k: not k.startswith('output') and ('Skill:' in k or 'skill file' in k)),
    ('writing code (output)',
     lambda k: k.startswith('output') and any(w in k for w in ('write files', 'edit files', 'Write ', 'Edit '))),
    ('code and edit results kept in context',
     lambda k: not k.startswith('output') and any(w in k for w in ('write files', 'edit files', 'Write', 'Edit'))),
    ('preview images', lambda k: 'preview image' in k and not k.startswith('output')),
    ('preview / validate / build text', lambda k: not k.startswith('output') and
     any(w in k for w in ('preview-zul', 'validate-zul', 'inspect-project', 'detect-pattern', 'mvn'))),
    ('exploring the project (find, cat)', lambda k: k == 'Bash: other'),
    ('other output (thinking, commands, final report)', lambda k: k.startswith('output')),
]


def label(tool):
    name, inp = tool.get('name'), tool.get('input', {})
    if name == 'Skill':
        return 'Skill: load SKILL.md'
    if name == 'Read':
        p = inp.get('file_path', '')
        if '/skills/zul-writer/' in p:
            return 'Read skill file: ' + p.split('/skills/zul-writer/')[1]
        return 'Read preview image' if p.endswith('.png') else 'Read project file'
    if name in ('Write', 'Edit'):
        p = inp.get('file_path', '')
        return f'{name} ' + ('.zul' if p.endswith('.zul') else '.java' if p.endswith('.java') else 'other')
    if name == 'Bash':
        c = inp.get('command', '')
        tags = []
        if re.search(r'cat\s*>', c):
            tags.append('write files')
        if 'python3 -' in c or 'sed -i' in c:
            tags.append('edit files')
        if re.search(r'cat\s+[^>|]*\.claude/skills|cat\s+\$S', c):
            tags.append('cat skill files')
        tags += [x for x in dict.fromkeys(re.findall(r'([\w-]+\.py)\b', c)) if x in SKILL_SCRIPTS]
        if 'mvn' in c:
            tags.append('mvn')
        return 'Bash: ' + ('+'.join(tags) or 'other')
    return name or 'unknown'


def size_of(content):
    """Rough size in characters; an image counts as ~1,600 tokens, not its base64 length."""
    if isinstance(content, list):
        return sum(6400 if isinstance(x, dict) and x.get('type') == 'image' else len(json.dumps(x)) for x in content)
    return len(json.dumps(content))


def breakdown(path, show_calls):
    calls, pending, tools_by_id, seen = [], [('opening prompt + system', 1)], {}, {}
    total_out, billed = 0, 0.0
    for line in open(path, encoding='utf-8'):
        ev = json.loads(line)
        msg = ev.get('message') or {}
        if ev.get('type') == 'assistant':
            mid = msg.get('id')
            if mid not in seen:
                seen[mid] = {'usage': msg.get('usage', {}), 'in': pending, 'tools': [], 'chars': 0}
                calls.append(seen[mid])
                pending = []
            for c in msg.get('content') or []:
                seen[mid]['chars'] += len(json.dumps(c.get('input') or c.get('text') or c.get('thinking') or ''))
                if c.get('type') == 'tool_use':
                    tools_by_id[c['id']] = c
                    seen[mid]['tools'].append(label(c))
        elif ev.get('type') == 'result':
            total_out, billed = ev['usage']['output_tokens'], ev['total_cost_usd']
        elif ev.get('type') == 'user':
            for c in msg.get('content') or []:
                if not isinstance(c, dict):
                    continue
                if c.get('type') == 'tool_result':
                    pending.append((label(tools_by_id.get(c.get('tool_use_id'), {})), size_of(c.get('content'))))
                elif c.get('type') == 'text':  # the Skill tool's body arrives as a separate text block
                    text = c.get('text', '')
                    lab = 'Skill: SKILL.md body' if text.startswith('Base directory for this skill') else 'user text'
                    pending.append((lab, len(text)))
    n, chars = len(calls), sum(c['chars'] for c in calls) or 1
    by, modelled = defaultdict(float), 0.0
    for i, c in enumerate(calls, 1):
        u = c['usage']
        cw, cr = u.get('cache_creation_input_tokens', 0), u.get('cache_read_input_tokens', 0)
        out = total_out * c['chars'] / chars
        modelled += cw * WRITE + cr * READ + out * OUTPUT + u.get('input_tokens', 0) * INPUT
        sizes = sum(s for _, s in c['in']) or 1
        for lab, s in c['in']:  # shared by the results that came in, by their size
            by[lab] += cw * (WRITE + READ * (n - i)) * s / sizes
        asks = c['tools'] or ['final answer / text']
        for lab in asks:
            by['output: ' + lab] += out * OUTPUT / len(asks)
        if show_calls:
            print(f'{i:2d} write={cw:6d} read={cr:7d} out={out:6.0f}  in={[lab for lab, _ in c["in"]]}  asks={c["tools"]}')
    return {'calls': n, 'modelled_usd': modelled, 'billed_usd': billed, 'by_source': dict(by)}


def bucket(key):
    return next((name for name, test in BUCKETS if test(key)), 'other')


def main(paths, show_calls):
    runs = []
    for p in paths:
        name = os.path.basename(os.path.dirname(os.path.abspath(p))).removesuffix('.out')
        if show_calls:
            print(f'== {name}')
        d = breakdown(p, show_calls)
        b = defaultdict(float)
        for k, v in d['by_source'].items():
            b[bucket(k)] += v
        runs.append((name, d, b))
    print('| USD | ' + ' | '.join(r[0] for r in runs) + ' |')
    print('|---|' + '---|' * len(runs))
    for name in [n for n, _ in BUCKETS] + ['other']:
        if any(r[2].get(name) for r in runs):
            print(f'| {name} | ' + ' | '.join(f'{r[2].get(name, 0):.3f}' for r in runs) + ' |')
    print('| **billed** | ' + ' | '.join(f"**{r[1]['billed_usd']:.3f}**" for r in runs) + ' |')
    print('| modelled (check) | ' + ' | '.join(f"{r[1]['modelled_usd']:.3f}" for r in runs) + ' |')
    print('| API calls | ' + ' | '.join(str(r[1]['calls']) for r in runs) + ' |')


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if a != '--calls']
    if not args:
        sys.exit(__doc__)
    main(args, '--calls' in sys.argv)
