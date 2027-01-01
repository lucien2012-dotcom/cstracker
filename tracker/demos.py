"""Téléchargement et décompression des démos."""
import bz2
import gzip
import hashlib
from urllib.parse import urlsplit

import requests

MAX_DOWNLOAD = 1024 ** 3
MAX_DEMO = 3 * 1024 ** 3
ALLOWED_HOSTS = (".valve.net", ".steamcontent.com")
EXTENSIONS = (".dem", ".dem.bz2", ".dem.gz", ".dem.zst")
CHUNK = 1024 * 1024


class DemoUnavailable(Exception):
    """La démo n'existe plus (Valve les garde environ 30 jours)."""


class DownloadError(Exception):
    pass


def download(url, destination, get=requests.get):
    host = (urlsplit(url).hostname or "").lower()
    if urlsplit(url).scheme not in ("http", "https") or not host.endswith(ALLOWED_HOSTS):
        raise DownloadError(f"Adresse de démo refusée : {host or url[:60]}")
    try:
        with get(url, stream=True, timeout=60, allow_redirects=False) as response:
            if response.status_code in (404, 410):
                raise DemoUnavailable("Démo expirée chez Valve.")
            if response.status_code != 200:
                raise DownloadError(f"Téléchargement refusé (HTTP {response.status_code}).")
            size = 0
            with open(destination, "wb") as handle:
                for chunk in response.iter_content(CHUNK):
                    size += len(chunk)
                    if size > MAX_DOWNLOAD:
                        raise DownloadError("Démo trop grosse.")
                    handle.write(chunk)
    except requests.RequestException as exc:
        raise DownloadError(f"Téléchargement interrompu ({type(exc).__name__}).") from None


def _open_compressed(path):
    with open(path, "rb") as handle:
        magic = handle.read(4)
    if magic.startswith(b"BZh"):
        return bz2.open(path, "rb")
    if magic.startswith(b"\x1f\x8b"):
        return gzip.open(path, "rb")
    if magic == b"\x28\xb5\x2f\xfd":
        import zstandard

        return zstandard.ZstdDecompressor().stream_reader(open(path, "rb"), closefd=True)
    return open(path, "rb")


def unpack(source, destination):
    """Décompresse si besoin vers destination et renvoie le SHA-256 de la démo."""
    digest = hashlib.sha256()
    size = 0
    try:
        with _open_compressed(source) as stream, open(destination, "wb") as handle:
            while chunk := stream.read(CHUNK):
                size += len(chunk)
                if size > MAX_DEMO:
                    raise DownloadError("Démo décompressée trop grosse.")
                digest.update(chunk)
                handle.write(chunk)
    except DownloadError:
        raise
    except Exception as exc:
        raise DownloadError(f"Fichier illisible ou tronqué : {exc}") from exc
    return digest.hexdigest()
