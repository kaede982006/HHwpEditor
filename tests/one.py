"""시험 하나를 돌리고, LibreOffice 종료 처리를 기다리지 않고 끝낸다.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import atexit
import faulthandler
import os
import sys
import unittest

if __name__ == "__main__":
    faulthandler.dump_traceback_later(int(os.environ.get("HOFFICE_TEST_LIMIT", 60)), exit=True)
    result = unittest.main(module=None, argv=[sys.argv[0], *sys.argv[1:]], exit=False).result
    sys.stderr.flush()
    atexit._run_exitfuncs()
    os._exit(0 if result.wasSuccessful() else 1)
