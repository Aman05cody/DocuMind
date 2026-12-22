"""Disposable parser process. Input and output use a narrow JSON protocol."""
import json
import sys
from dataclasses import asdict

from .config import IngestionError, Limits


def main():
    ext, config = sys.argv[1:]
    limits = Limits(**json.loads(config))
    if sys.platform != "win32":
        import resource
        # Bound one parsing process. No hard address-space cap on Windows.
        if sys.platform.startswith("linux"):
            resource.setrlimit(resource.RLIMIT_AS, (384 * 1024**2, 384 * 1024**2))
        resource.setrlimit(resource.RLIMIT_CPU, (limits.timeout_s, limits.timeout_s + 1))
    try:
        from .parsers import extract
        data = sys.stdin.buffer.read(limits.upload_bytes + 1)
        blocks, warnings = extract(ext, data, limits)
        result = {"blocks": [asdict(b) for b in blocks], "warnings": warnings}
    except IngestionError as exc:
        result = {"error": exc.code, "message": str(exc)}
    except MemoryError:
        result = {"error": "parser_resource_limit", "message": "Parser memory limit exceeded"}
    except Exception:
        result = {"error": "parser_failure", "message": "Document could not be processed"}
    sys.stdout.write(json.dumps(result, ensure_ascii=True))


if __name__ == "__main__":
    main()
