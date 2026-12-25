"""Static analysis helpers for sensitive files, secret patterns, and relative path traps."""

from __future__ import annotations

from html.parser import HTMLParser
import posixpath
import re
from urllib.parse import unquote, urlparse

SENSITIVE_EXACT_NAMES: dict[str, tuple[str, str]] = {
    ".env": ("error", "Environment variable file leaked into release bundle."),
    ".env.local": ("error", "Local environment variable file leaked into release bundle."),
    ".env.production": ("error", "Production environment file leaked into release bundle."),
    ".npmrc": ("error", "NPM registry config may expose auth tokens."),
    ".pypirc": ("error", "PyPI credentials file leaked into bundle."),
    "id_rsa": ("error", "SSH private key leaked into release bundle."),
    "id_ed25519": ("error", "SSH private key leaked into release bundle."),
    ".ds_store": ("warning", "macOS Finder metadata file increases archive noise."),
    "thumbs.db": ("warning", "Windows Explorer thumbnail cache leaked into bundle."),
    "desktop.ini": ("warning", "Windows folder metadata leaked into bundle."),
}

SENSITIVE_DIR_SEGMENTS: set[str] = {".git", ".svn", ".hg", "__macosx", ".idea", ".vscode"}

SENSITIVE_EXTENSIONS: dict[str, tuple[str, str]] = {
    ".pem": ("error", "PEM certificate or private key file found in bundle."),
    ".key": ("error", "Private key file found in bundle."),
    ".p12": ("error", "PKCS#12 certificate store found in bundle."),
    ".pfx": ("error", "PFX certificate archive found in bundle."),
    ".keystore": ("error", "Signing keystore found in bundle."),
    ".jks": ("error", "Java keystore found in bundle."),
    ".map": ("warning", "Source map (.map) exposes unminified original source tree."),
    ".psd": ("warning", "Raw Photoshop source file inflates bundle size."),
    ".blend": ("warning", "Raw Blender project file inflates bundle size."),
    ".bak": ("warning", "Backup file leaked into release bundle."),
    ".orig": ("warning", "Merge backup file leaked into release bundle."),
    ".sql": ("error", "Raw SQL dump file found in client bundle."),
}

SECRET_REGEXES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("AWS Access Key ID", re.compile(r"\bA[K]IA[0-9A-Z]{16}\b")),
    ("GitHub Personal Access Token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{50,})\b")),
    ("Stripe Live Secret Key", re.compile(r"\bsk_live_[0-9a-zA-Z]{24,}\b")),
    ("Slack Token", re.compile(r"\bxox[baprs]-[0-9A-Za-z-]{10,}\b")),
    ("Private Key PEM Block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
    ("Local Workstation Path", re.compile(r"(?:[A-Za-z]:\\Users\\[A-Za-z0-9._-]+\\|/Users/[A-Za-z0-9._-]+/|/home/[A-Za-z0-9._-]+/)")),
)

TEXT_SCAN_EXTENSIONS: set[str] = {
    ".html", ".htm", ".js", ".mjs", ".cjs", ".css", ".json", ".txt", ".xml", ".plist",
}
IMAGE_EXTENSIONS: set[str] = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".svg", ".avif", ".ktx2"}
AUDIO_EXTENSIONS: set[str] = {".mp3", ".ogg", ".wav", ".m4a", ".aac", ".flac", ".opus"}

CSS_URL_RE = re.compile(r"""url\(\s*['"]?([^'")]+)['"]?\s*\)""", re.IGNORECASE)
JS_ASSET_REF_RE = re.compile(
    r"""['"]([^'"\r\n]{1,180}\.(?:png|jpg|jpeg|webp|gif|svg|bmp|mp3|ogg|wav|m4a|json|wasm|bin|atlas))['"]""",
    re.IGNORECASE,
)


class HTMLReferenceExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.scripts: list[str] = []
        self.stylesheets: list[str] = []
        self.media_refs: list[str] = []
        self.anchors: list[str] = []
        self.has_viewport_meta: bool = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        amap = {k.lower(): (v or "") for k, v in attrs}
        t = tag.lower()
        if t == "script" and amap.get("src"):
            self.scripts.append(amap["src"].strip())
        elif t == "link":
            rel = amap.get("rel", "").lower()
            href = amap.get("href", "").strip()
            if href:
                if "stylesheet" in rel or href.lower().endswith(".css"):
                    self.stylesheets.append(href)
                else:
                    self.media_refs.append(href)
        elif t in ("img", "audio", "video", "source") and amap.get("src"):
            self.media_refs.append(amap["src"].strip())
        elif t == "a" and amap.get("href"):
            self.anchors.append(amap["href"].strip())
        elif t == "meta" and amap.get("name", "").lower() == "viewport":
            self.has_viewport_meta = True


def is_external_url(ref: str) -> bool:
    low = ref.strip().lower()
    return low.startswith(("http://", "https://", "//"))


def extract_hostname(url: str) -> str:
    normalized = "https:" + url if url.startswith("//") else url
    return (urlparse(normalized).hostname or "").lower()


def domain_is_allowed(hostname: str, allowlist: tuple[str, ...] | list[str]) -> bool:
    if not hostname:
        return False
    for allowed in allowlist:
        dom = allowed.lower().lstrip(".")
        if hostname == dom or hostname.endswith("." + dom):
            return True
    return False


def classify_local_ref_trap(
    raw_ref: str,
    source_file: str,
    inventory_exact: set[str],
    inventory_lower_map: dict[str, str],
) -> tuple[str, str] | None:
    """Return (rule_id, message) if a local asset reference contains a portal path trap."""
    ref = raw_ref.strip()
    if not ref or ref.startswith(("#", "data:", "blob:", "javascript:", "mailto:", "tel:")):
        return None
    if is_external_url(ref):
        return None

    low = ref.lower()
    if low.startswith("file://") or re.match(r"^[a-zA-Z]:[\\/]", ref):
        return ("PATH_LOCAL_FILESYSTEM", f"Filesystem-bound URL '{ref}' will fail in browser sandboxes.")

    if "\\" in ref:
        return ("PATH_WINDOWS_BACKSLASH", f"Backslash path '{ref}' breaks on POSIX portal CDNs; use '/'.")

    clean = ref.split("?", 1)[0].split("#", 1)[0]
    if not clean:
        return None

    if clean.startswith("/"):
        return (
            "PATH_ROOT_ABSOLUTE",
            f"Root-absolute reference '{ref}' breaks when hosted under portal subpaths (e.g. /games/<slug>/index.html); use './{clean.lstrip('/')}'.",
        )

    decoded = unquote(clean)
    base_dir = posixpath.dirname(source_file)
    joined = posixpath.normpath(posixpath.join(base_dir, decoded)) if base_dir else posixpath.normpath(decoded)
    if joined.startswith("../") or joined == "..":
        return ("PATH_ESCAPES_BUNDLE_ROOT", f"Relative reference '{ref}' resolves outside bundle root ('{joined}').")

    if " " in clean:
        return ("PATH_UNENCODED_SPACE", f"Asset reference '{ref}' contains unencoded spaces.")

    if joined not in inventory_exact:
        case_match = inventory_lower_map.get(joined.lower())
        if case_match:
            return (
                "PATH_CASE_MISMATCH",
                f"Case mismatch: code references '{joined}' but archive contains '{case_match}' (404 on Linux CDNs).",
            )
        return ("PATH_MISSING_ASSET", f"Referenced local asset '{ref}' (resolved: '{joined}') does not exist in bundle.")

    return None
