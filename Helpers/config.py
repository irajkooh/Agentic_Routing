from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "Data" / "Synthetic"
load_dotenv(ROOT / ".env")
