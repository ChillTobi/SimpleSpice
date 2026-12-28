import multiprocessing
import sys


def main() -> int:
    # In a built program, the simulation process starts here too. It needs no window.
    multiprocessing.freeze_support()
    from simplespice.app import main as start
    return start()


if __name__ == "__main__":
    sys.exit(main())
