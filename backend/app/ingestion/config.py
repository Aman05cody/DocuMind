from dataclasses import dataclass


@dataclass(frozen=True)
class Limits:
    upload_bytes: int = 5 * 1024 * 1024
    max_pages: int = 100
    max_chars: int = 500_000
    max_chunks: int = 300
    max_documents: int = 20
    max_total_chunks: int = 3000
    max_zip_entries: int = 500
    max_zip_bytes: int = 20 * 1024 * 1024
    timeout_s: int = 20
    chunk_tokens: int = 200
    overlap_tokens: int = 32

    def __post_init__(self):
        if not 1 <= self.chunk_tokens <= 254 or not 0 <= self.overlap_tokens < self.chunk_tokens:
            raise ValueError("chunk_tokens must be 1..254 and overlap must be smaller")
        ceilings = {
            "upload_bytes": 5 * 1024 * 1024, "max_pages": 100,
            "max_chars": 500_000, "max_chunks": 300, "max_documents": 20,
            "max_total_chunks": 3000, "max_zip_entries": 500,
            "max_zip_bytes": 20 * 1024 * 1024, "timeout_s": 30,
        }
        for field, ceiling in ceilings.items():
            if not 1 <= getattr(self, field) <= ceiling:
                raise ValueError(f"{field} must be 1..{ceiling}")


class IngestionError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)
