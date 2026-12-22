"""시험을 하나씩 별도 프로세스에서, 컴퓨터가 버티는 만큼 동시에 돌린다.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import ast
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_LIMIT = 45  # 시험 하나에 주는 시간(초)


def discover(patterns):
    """창을 띄우는 모듈을 여기서 불러오지 않도록 소스만 읽어 시험 이름을 모은다."""
    for path in sorted(_HERE.glob("test_*.py")):
        for case in ast.parse(path.read_text("utf-8")).body:
            for item in getattr(case, "body", ()):
                if isinstance(case, ast.ClassDef) and getattr(item, "name", "").startswith("test_"):
                    name = f"{path.stem}.{case.name}.{item.name}"
                    if not patterns or any(p in name for p in patterns):
                        yield name


def run(name):
    # 시험이 중간에 죽어도 임시 파일이 남지 않게 폴더를 바깥에서 만들고 지운다.
    with tempfile.TemporaryDirectory(prefix="hhwpeditor-test-", ignore_cleanup_errors=True) as folder:
        env = {**os.environ, "HHWPEDITOR_TEST_LIMIT": str(_LIMIT), "TMPDIR": folder}
        log = Path(folder) / "log"
        with log.open("wb") as output:
            process = subprocess.Popen([sys.executable, str(_HERE / "one.py"), name], env=env, stdout=output,
                                       stderr=subprocess.STDOUT, start_new_session=True)
            status = process.wait()
        # 시험이 멎으면 띄운 WebKit 프로세스가 남는다. 같은 세션의 프로세스를 모두 끝낸다.
        subprocess.run(["pkill", "-KILL", "-s", str(process.pid)], check=False)
        return name, status, log.read_text("utf-8", "replace")


def main(patterns):
    failed = total = 0
    with ThreadPoolExecutor(max(2, (os.cpu_count() or 2) // 2)) as pool:
        for name, status, output in pool.map(run, discover(patterns)):
            total += 1
            failed += status != 0
            print(f"{'통과' if status == 0 else '실패'}  {name}", flush=True)
            if status or "Traceback" in output:
                print(output)
    print(f"{total}개 가운데 {total - failed}개 통과")
    return 1 if failed or not total else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
