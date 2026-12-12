"""Verify catalog consolidation, identity and reference coverage, not financial truth."""
import json
from build_consolidated_catalog import verify


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
