# Content status

Where each edition and revision stands in terms of review and testing. Check here before trusting a
sheet at the table - not every edition has had the same scrutiny.

## Legend

| Status | Meaning |
| --- | --- |
| ✅ Reviewed | Content was proof-read against the source material and checked in a rendered PDF. Considered accurate and safe to use. |
| ⚠️ Unreviewed | Content was generated and has **not** been proof-read or verified against the rules. Use at your own risk. |

## Editions

### 11th edition

| Revision | Language | Status | Notes |
| --- | --- | --- | --- |
| `2026-06-01-00` | `en` | ✅ Reviewed | Transcribed from the community cheat sheet credited in the [README](../README.md#acknowledgements), then proof-read. This is the reference content all other sheets derive from. |
| `2026-06-01-00` | `de` | ✅ Reviewed | Translated from the English revision above and proof-read. |
| `2026-12-09-00` | `en` | ✅ Reviewed | `2026-06-01-00` updated to the official online core rules v1.7 (December 2026 update). The 10 CP cap is carried over unchanged; it is not part of the core rules. |
| `2026-12-09-00` | `de` | ✅ Reviewed | Same changes as `en`, plus German terminology fixes. |

## What "reviewed" means here

- **Reviewed** - someone read the content against the source material, and looked at the rendered
  PDF for layout and page-break problems.
- **Unreviewed** - the YAML renders and passes the automated checks (`uv run poe check`), but that
  only proves the pipeline works; it says nothing about whether the rules text is correct.

Corrections are welcome - see [DEVELOPMENT.md](DEVELOPMENT.md) for how to contribute, and
[CONTENT_AUTHORING.md](CONTENT_AUTHORING.md) for the content format.
