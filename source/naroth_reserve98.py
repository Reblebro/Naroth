"""Reserve evaluation. Preserves the original evaluator and inference format."""
from pathlib import Path
import cognition_eval97 as frozen
frozen.DATA=Path(__file__).resolve().parent/"naroth-broad-reserve-v2.json"
if __name__=="__main__":frozen.main()
