import sys
import os

# Ensure the current directory is in sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src import mineru_qt_app

if __name__ == "__main__":
    print("🚀 Launching MinerU PDF Parser...")
    mineru_qt_app.main()
