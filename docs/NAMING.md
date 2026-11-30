# PyRORB naming and compatibility

## Current identity

| Surface | Name |
| --- | --- |
| Product display name | **PyRORB** |
| GitHub repository | [Chain-Frost/pyrorb](https://github.com/Chain-Frost/pyrorb) |
| Python distribution metadata | `pyrorb` |
| Python import package | `pyrorb` |
| Bootstrap development version | `0.0.0.dev0` |

Install from a source checkout as described in the [quickstart](QUICKSTART.md). [Preliminary v26.11.24.1](https://github.com/Chain-Frost/pyrorb/releases/tag/v26.11.24.1) is published. Final MVP publication and scientific qualification remain separately gated; changing local metadata does not publish another package. Owner decision #266 (29 November 2026): `pyrorb` is the sole import package, with no compatibility aliases, fallback modules or old `python -m runoff_routing.<module>` entry points. Use `python -m pyrorb.<module>` instead; subcommands and options are unchanged. This is an intentional breaking change to the Python import/module path. Existing published wheels retain their historical namespace.

PyRORB implements selected RORB rainfall–runoff procedures. It is an independent project and is not endorsed by RORB's authors or custodians. The name does not expand its documented engine capabilities or scientific acceptance.

## Stable compatibility identifiers

The import-package rename leaves engine IDs and numerical profiles, stored engine selections, schemas and JSON `format` identifiers unchanged. Existing `python-runoff-routing-*` format strings remain the supported values; changing their spelling would require a separately scoped compatibility decision and migration.

Installed-package version lookup uses the distribution name `pyrorb`. The package-code fingerprint retains the exact historical domain bytes `b"python-runoff-routing:package-code-v1\x00"` and the `package-code-v1-sha256:` revision prefix. The actual package paths and source bytes participate in the fingerprint, so the clean rename produces a new implementation identity. Resume, replay and attribution of old checkpoints require their exact original runtime; never rewrite their identity. The native-capture manifest's `generator.name` remains `python-runoff-routing` as a legacy provenance identifier. Preserve deterministic sampling domains and protocol identifiers independently of display branding.

## Current links and historical evidence

Maintained navigation uses `https://github.com/Chain-Frost/pyrorb`. Dated work records, research notes, curated fixtures, source identities and hashes remain historical evidence. Existing commit-pinned source links and action-run receipts retain their recorded URLs, including the former repository name. Do not apply a repository-wide text replacement to those records, formats or provenance bytes.

The [compatibility contract](COMPATIBILITY.md) and [development guide](DEVELOPMENT.md) govern changes beyond current product identity.
