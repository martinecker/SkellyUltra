#!/usr/bin/env python3
"""Run the Skelly Ultra REST server from this folder.

    python3 run_server.py [--keepalive] [--verbose] ...

The same as `python -m skelly_ultra_srv` from the parent folder;
`--help` lists the options and their environment variables.
"""

import sys
from pathlib import Path

# The parent folder holds the skelly_ultra_srv package
sys.path.insert(0, str(Path(__file__).parent.parent))

from skelly_ultra_srv.cli import main

if __name__ == "__main__":
    main()
