"""Launch Research Desk.

In PyCharm: right-click this file → Run 'main', or use the "Research Desk" run configuration.
From a terminal:  uv run research-desk   (or  python main.py)
"""

import sys

from research_desk.app import main

if __name__ == "__main__":
    sys.exit(main())
