"""Turn a raw log into the only log text that may leave the process.

The order matters:

1. Clean first: a colour code directly before a token hides it from the patterns.
2. Redact the whole log, not the excerpt: a private key cut in half by the excerpt has
   no BEGIN line left to recognise it by.
3. Cut the excerpt last.
"""

from __future__ import annotations

from dataclasses import dataclass

from ci_triage.processing.preprocess import Excerpt, ExcerptConfig, build_excerpt, clean_log
from ci_triage.processing.redact import redact_log_lines


@dataclass(frozen=True)
class PreparedLog:
    excerpt: Excerpt
    redactions: dict[str, int]  # kind -> number redacted, over the whole log

    @property
    def text(self) -> str:
        """Exactly what the model sees."""
        return self.excerpt.render()


def prepare_log(raw: str, config: ExcerptConfig | None = None) -> PreparedLog:
    lines, total_lines = clean_log(raw)
    redacted, counts = redact_log_lines(lines)
    return PreparedLog(build_excerpt(list(redacted), total_lines, config), counts)
