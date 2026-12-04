import json
import os
import subprocess

from gateway.db import ROOT
from scripts.harness import instance

if __name__ == "__main__":
    with instance() as (_, _, credentials, url, _):
        env = dict(
            os.environ,
            GULFCONNECT_TEST_URL=url,
            GULFCONNECT_TEST_CREDENTIALS=json.dumps(credentials),
        )
        raise SystemExit(
            subprocess.run(
                ["npm.cmd", "test"], cwd=ROOT / "frontend", env=env
            ).returncode
        )
