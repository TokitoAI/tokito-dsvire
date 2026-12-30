"""Static-site resolution for the DS-ViRe public landing page.

The public site in ``website/public`` is bundled into the wheel at
``dsvire/static/site`` (see ``pyproject.toml`` and the ``Dockerfile``) so a
packaged install serves it without a source checkout. In an editable install
the bundled directory is absent, so we fall back to the ``website/public``
directory that sits beside ``src`` in the repository checkout.

Only explicitly named, packaged assets can be served.
"""

from __future__ import annotations

from pathlib import Path

_PACKAGE_DIR = Path(__file__).resolve().parent

# The public route and packaging test share this inventory.
PUBLIC_ASSETS = {
    "app.js": "text/javascript",
    "bench-data.js": "text/javascript",
    "site.css": "text/css",
    "tokito-mark.svg": "image/svg+xml",
    "ibm-plex-OFL.txt": "text/plain",
    "tokito-mcp-MIT.txt": "text/plain",
    "ibm-plex-sans-400.woff2": "font/woff2",
    "ibm-plex-sans-500.woff2": "font/woff2",
    "ibm-plex-sans-600.woff2": "font/woff2",
    "ibm-plex-mono-400.woff2": "font/woff2",
    "ibm-plex-mono-500.woff2": "font/woff2",
}


def _bundled_site() -> Path:
    return _PACKAGE_DIR / "static" / "site"


def _checkout_site() -> Path:
    # src/dsvire -> src -> repository root -> website/public
    return _PACKAGE_DIR.parent.parent / "website" / "public"


def site_root() -> Path:
    """Return the directory that holds ``index.html`` and ``assets/``."""
    for candidate in (_bundled_site(), _checkout_site()):
        if (candidate / "index.html").is_file():
            return candidate
    raise FileNotFoundError(
        "DS-ViRe static site not found: run from a checkout with website/public, "
        "or build a wheel that bundles it as dsvire/static/site."
    )


def resolve_asset(name: str) -> Path | None:
    """Accept a single known filename in the read-only site distribution."""
    if name not in PUBLIC_ASSETS:
        return None
    root = site_root() / "assets"
    target = root / name
    if root.is_symlink() or target.is_symlink() or not target.is_file():
        return None
    return target
