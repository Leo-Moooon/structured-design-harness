"""시연 기록 폴더를 재실행한다. `sdh replay`와 같은 명령이다.

poetry run python tools/replay_session.py examples/s1_request3/run1 examples/s4_request7/run1
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.__main__ import cmd  # noqa: E402  # pylint: disable=wrong-import-position

if __name__ == "__main__":
    cmd(["replay", *sys.argv[1:]])  # pylint: disable=no-value-for-parameter
