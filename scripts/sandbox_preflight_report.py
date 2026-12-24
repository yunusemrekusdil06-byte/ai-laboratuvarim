"""Report runtime inventory only; no provider launch or authorization."""
import json
from scripts.sandbox_preflight import inspect_runtime

def main():
    print(json.dumps(inspect_runtime(), sort_keys=True))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
