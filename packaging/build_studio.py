"""HOP 편집 화면(studio/)을 빌드해 hhwpeditor/web/에 놓는다. 화면을 고쳤을 때만 필요하다.

Node.js 22.18 이상과 git이 있어야 하고, 처음 한 번은 인터넷에 접속한다. rhwp의 원본 소스는 정해 둔 커밋만 쓴다.
SPDX-License-Identifier: GPL-3.0-or-later
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUDIO = ROOT / "studio"
RHWP = STUDIO / "third_party/rhwp"
_FILES = ("/LICENSE", "/THIRD_PARTY_LICENSES.md", "/rhwp-studio/", "/rhwp-shared/", "/assets/fonts/*.json")


def run(*command, cwd=STUDIO):
    subprocess.run(command, cwd=cwd, check=True, env={**os.environ, "COREPACK_ENABLE_DOWNLOAD_PROMPT": "0"})


def fetch_rhwp():
    source = json.loads((ROOT / "data/engine/PROVENANCE.json").read_text("utf-8"))
    if not RHWP.exists():
        run("git", "clone", "--quiet", "--depth", "1", "--filter=blob:none", "--no-checkout",
            "--branch", source["tag"], source["source"], str(RHWP))
        run("git", "sparse-checkout", "set", "--no-cone", *_FILES, cwd=RHWP)
        run("git", "checkout", "--quiet", cwd=RHWP)
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=RHWP, check=True, text=True,
                          stdout=subprocess.PIPE).stdout.strip()
    if head != source["commit"]:
        sys.exit(f"{RHWP}의 커밋이 {source['commit']}이 아닙니다. 폴더를 지우고 다시 실행해 주세요.")


def main():
    missing = [name for name in ("node", "corepack", "git") if not shutil.which(name)]
    if missing:
        sys.exit(f"먼저 설치해 주세요: {', '.join(missing)}")
    fetch_rhwp()
    run("corepack", "pnpm", "install", "--frozen-lockfile", "--ignore-scripts")
    for command in (["tsc"], ["vitest", "run"], ["vite", "build"]):
        run(str(STUDIO / "node_modules/.bin" / command[0]), *command[1:])


if __name__ == "__main__":
    main()
