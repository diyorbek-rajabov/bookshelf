"""Static files storage for production."""

from whitenoise.storage import CompressedManifestStaticFilesStorage


class StaticStorage(CompressedManifestStaticFilesStorage):
    """Hashed + compressed files, with ES module imports rewritten.

    ``import { Shelf } from "./shelf.js"`` inside app.js becomes
    ``"./shelf.<hash>.js"`` so every module can be cached forever and a new
    deploy never mixes old and new modules.
    """

    support_js_module_import_aggregation = True
    # Don't fail the whole collectstatic on a missing file referenced from a
    # third-party stylesheet (e.g. admin source maps).
    manifest_strict = False
