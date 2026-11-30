"""커밋 전에 비밀 값·개인 정보가 섞였는지 검사한다.

  python scripts/check_secrets.py --staged   # 커밋하려는 파일만 (pre-commit 훅이 부름)
  python scripts/check_secrets.py --all      # 저장소에 올라갈 모든 파일

발견해도 값 자체는 출력하지 않고 '어느 파일 몇째 줄, 무슨 종류'만 알려 준다.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

BLOCKED_NAMES = re.compile(r"(^|/)(\.env(\..*)?|.*\.pem|.*\.key|.*\.p12|credentials\.json|id_rsa.*)$", re.I)
ALLOWED_NAMES = {".env.example"}

PATTERNS = [
    ("텔레그램 봇 토큰", re.compile(r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b")),
    ("GitHub 토큰", re.compile(r"\b(ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}\b|\bgithub_pat_[A-Za-z0-9_]{40,}\b")),
    ("Vercel/일반 API 키", re.compile(r"(?i)\b(api[_-]?key|secret|access[_-]?token|auth[_-]?token)\b\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{20,}")),
    ("개인 키", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("AWS 키", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("휴대폰 번호", re.compile(r"\b01[016789][-. ]?\d{3,4}[-. ]?\d{4}\b")),
    ("주민등록번호", re.compile(r"\b\d{6}-[1-4]\d{6}\b")),
]
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
EMAIL_OK = re.compile(r"(@users\.noreply\.github\.com|@anthropic\.com|@example\.(com|org)|@tradingview\.com)$", re.I)


def repo_top() -> Path:
    out = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=ROOT, capture_output=True, text=True)
    return Path(out.stdout.strip()) if out.returncode == 0 and out.stdout.strip() else ROOT


TOP = repo_top()  # 저장소 맨 위 (stock-information). 저장소 전체 파일을 검사한다.


def git_files(staged: bool) -> list[str]:
    if staged:
        cmd = ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"]
    else:
        cmd = ["git", "ls-files", "--cached", "--others", "--exclude-standard"]
    out = subprocess.run(cmd, cwd=TOP, capture_output=True, text=True, encoding="utf-8")
    return [x for x in out.stdout.splitlines() if x.strip()]


def env_values() -> list[str]:
    """각 폴더 .env 안의 실제 값들(6자 이상). 이 값이 다른 파일에 섞였는지도 본다."""
    vals = []
    for p in [TOP / ".env", *TOP.glob("*/.env")]:
        if not p.is_file():
            continue
        for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                v = line.split("=", 1)[1].strip().strip('"').strip("'")
                if len(v) >= 6:
                    vals.append(v)
    return vals


def main() -> int:
    staged = "--all" not in sys.argv
    files = git_files(staged)
    secrets = env_values()
    problems: list[str] = []
    for f in files:
        name = f.replace("\\", "/")
        if BLOCKED_NAMES.search(name) and Path(name).name not in ALLOWED_NAMES:
            problems.append(f"{name}: 올리면 안 되는 파일 이름이에요 (.env·키 파일)")
            continue
        p = TOP / name
        if not p.is_file() or p.stat().st_size > 3_000_000:
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue  # 그림 등 이진 파일
        for i, line in enumerate(text.splitlines(), 1):
            for label, rx in PATTERNS:
                if rx.search(line):
                    problems.append(f"{name}:{i}: {label} 의심 값")
            for m in EMAIL.finditer(line):
                if not EMAIL_OK.search(m.group(0)):
                    problems.append(f"{name}:{i}: 개인 이메일 주소 의심 값")
            for v in secrets:
                if v in line:
                    problems.append(f"{name}:{i}: .env 에 있는 비밀 값과 같은 내용")
    if problems:
        print("✘ 비밀 값·개인 정보 검사에서 걸렸어요. 커밋을 멈춰요.")
        for p in sorted(set(problems)):
            print("  -", p)
        return 1
    print(f"✔ 비밀 값·개인 정보 검사 통과 ({len(files)}개 파일)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
