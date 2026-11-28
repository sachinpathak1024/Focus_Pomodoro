"""python -m focus_pomodoro [command] [--dashboard]"""
import sys

from .app import main

if __name__ == "__main__":
    sys.exit(main())
