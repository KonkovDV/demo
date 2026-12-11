"""Пересчёт метрик репозиториев для сайта.

Запуск:  python tools/metrics.py <папка с клонами> > data/repos.json

Каждый репозиторий должен лежать в <папка>/<имя> как полный клон
(достаточно `git clone --filter=blob:none`). Считается:
  * коммиты, дата первого и последнего коммита, коммиты по дням;
  * непустые строки кода по языкам без сторонних и сгенерированных каталогов;
  * тест-функции (Python def test_, Rust #[test], JS/TS it()/test() в тестовых
    файлах, C# [Fact]/[Test], C++ TEST()), теоремы Lean;
  * число workflow GitHub Actions и markdown-документов.
Это подсчёт по исходникам, а не прогон тестов: параметризованный тест
считается один раз, поэтому число прогоняемых тестов обычно больше.
"""
import json
import os
import re
import subprocess
import sys
from collections import Counter

EXT = {
    '.py': 'Python', '.rs': 'Rust', '.ts': 'TypeScript', '.tsx': 'TypeScript',
    '.js': 'JavaScript', '.mjs': 'JavaScript', '.jsx': 'JavaScript', '.cs': 'C#',
    '.cpp': 'C++', '.cc': 'C++', '.hpp': 'C++', '.h': 'C/C++', '.c': 'C',
    '.lean': 'Lean', '.swift': 'Swift', '.kt': 'Kotlin', '.java': 'Java',
    '.sql': 'SQL', '.go': 'Go', '.cwl': 'CWL', '.sh': 'Shell', '.ps1': 'PowerShell',
}
SKIP = re.compile(r'(^|/)(node_modules|vendor|third_party|dist|build|\.venv|venv|'
                  r'site-packages|__pycache__|\.next|out|target|bench-results|data|'
                  r'datasets|fixtures|samples|public/art|assets)(/|$)')


def git(path, *args):
    return subprocess.run(['git', '-C', path, *args], capture_output=True,
                          text=True).stdout


def repo_metrics(path):
    days = Counter(git(path, 'log', '--format=%as').split())
    files = git(path, 'ls-files').splitlines()
    loc, tests = Counter(), Counter()
    md, workflows = 0, 0
    for f in files:
        if f.endswith('.md'):
            md += 1
        if f.startswith('.github/workflows/') and f.endswith(('.yml', '.yaml')):
            workflows += 1
        lang = EXT.get(os.path.splitext(f)[1])
        if not lang or SKIP.search(f):
            continue
        fp = os.path.join(path, f)
        try:
            if os.path.getsize(fp) > 2_000_000:
                continue
            txt = open(fp, encoding='utf-8', errors='ignore').read()
        except OSError:
            continue
        loc[lang] += sum(1 for line in txt.splitlines() if line.strip())
        if lang == 'Python':
            tests['unit'] += len(re.findall(r'^\s*(?:async\s+)?def test_\w+', txt, re.M))
        elif lang == 'Rust':
            tests['unit'] += len(re.findall(r'#\[(?:tokio::)?test\]', txt))
        elif lang in ('TypeScript', 'JavaScript') and re.search(
                r'(\.test\.|\.spec\.|/tests?/|__tests__)', f):
            tests['unit'] += len(re.findall(r'^\s*(?:it|test)\s*\(', txt, re.M))
        elif lang == 'C#':
            tests['unit'] += len(re.findall(r'\[(?:Fact|Theory|Test|TestMethod)\b', txt))
        elif lang == 'C++' and 'test' in f.lower():
            tests['unit'] += len(re.findall(r'^\s*TEST(?:_F)?\s*\(', txt, re.M))
        elif lang == 'Lean':
            tests['lean'] += len(re.findall(r'^\s*(?:theorem|lemma)\s', txt, re.M))
        elif lang == 'Swift' and 'Test' in f:
            tests['unit'] += len(re.findall(r'func test\w+', txt))
    return {
        'commits': sum(days.values()),
        'first': min(days) if days else None,
        'last': max(days) if days else None,
        'days': dict(sorted(days.items())),
        'loc': dict(loc.most_common()),
        'loc_total': sum(loc.values()),
        'tests': tests['unit'],
        'lean_theorems': tests['lean'],
        'workflows': workflows,
        'docs_md': md,
    }


def main():
    root = sys.argv[1]
    out = {}
    for name in sorted(os.listdir(root), key=str.lower):
        p = os.path.join(root, name)
        if os.path.isdir(os.path.join(p, '.git')):
            out[name] = repo_metrics(p)
    json.dump(out, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write('\n')


if __name__ == '__main__':
    main()
