"""Where a built program starts. In a file outside the package, because PyInstaller puts the folder
of this file first in the search path."""

import sys

from simplespice.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
