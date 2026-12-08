"""URL validation. Rejects obviously wrong input before any network request."""

from __future__ import annotations

import re
from typing import NamedTuple
from urllib.parse import parse_qs, urlparse

YOUTUBE_HOSTS = {
    "youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com",
    "youtu.be", "www.youtu.be", "youtube-nocookie.com", "www.youtube-nocookie.com",
}


INSTAGRAM_HOSTS = {"instagram.com", "www.instagram.com", "m.instagram.com"}


class UrlCheck(NamedTuple):
    ok: bool
    url: str
    message: str = ""


def _normalize(raw: str) -> str:
    url = (raw or "").strip()
    if url and "://" not in url and (url.startswith("www.") or url.split("/")[0] in YOUTUBE_HOSTS | INSTAGRAM_HOSTS | {"pin.it", "pinterest.com"}):
        url = "https://" + url
    return url


def _parse(raw: str):
    url = _normalize(raw)
    if not url:
        return None, UrlCheck(False, "", "Paste a link first.")
    if any(ch.isspace() for ch in url):
        return None, UrlCheck(False, url, "That doesn't look like a valid link (it contains spaces).")
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc or "." not in parsed.netloc:
        return None, UrlCheck(False, url, "That doesn't look like a valid web link. It should start with https://")
    return parsed, UrlCheck(True, url)


def is_instagram(url: str) -> bool:
    return (urlparse(url).hostname or "").lower() in INSTAGRAM_HOSTS


_PINTEREST_HOST = re.compile(r"^(?:[\w-]+\.)*pinterest\.(?:com?\.[a-z]{2}|com|info|[a-z]{2})$")


def is_pinterest(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host == "pin.it" or bool(_PINTEREST_HOST.match(host))


def _check_pinterest(parsed, result: UrlCheck) -> UrlCheck:
    parts = [p for p in parsed.path.split("/") if p]
    short = (parsed.hostname or "").lower() == "pin.it" and parts
    if short:
        return result
    if len(parts) > 1 and parts[0] == "pin":
        if re.search(r"(?:^|--)\d+$", parts[1]):
            return result
        return UrlCheck(False, result.url, "That pin address can't be read. In Pinterest use Share, then Copy link.")
    return UrlCheck(False, result.url, "Paste the link to one pin, not a board or profile.")


def _check_instagram(parsed, result: UrlCheck) -> UrlCheck:
    parts = [p for p in parsed.path.split("/") if p]
    if parts[:1] == ["stories"]:
        return UrlCheck(False, result.url, "Instagram stories need a login, which K Downloader doesn't use.")
    if parts[:1] == ["share"] or any(p in ("p", "reel", "reels", "tv") for p in parts[:-1]):
        return result
    return UrlCheck(False, result.url, "Paste the link to one Instagram post or reel, not a profile.")


def check_playlist_url(raw: str) -> UrlCheck:
    parsed, result = _parse(raw)
    if parsed is None:
        return result
    host = (parsed.hostname or "").lower()
    if host in INSTAGRAM_HOSTS:
        return UrlCheck(False, result.url, "Instagram has no playlists.")
    if is_pinterest(result.url):
        return UrlCheck(False, result.url, "Pinterest boards aren't supported.")
    if host in YOUTUBE_HOSTS:
        playlist_id = (parse_qs(parsed.query).get("list") or [""])[0]
        if not playlist_id:
            return UrlCheck(False, result.url,
                            "This link has no playlist in it. A playlist link contains 'list='.")
        if playlist_id in ("WL", "LL"):
            return UrlCheck(False, result.url,
                            "Watch Later and Liked videos are private lists that need your login, "
                            "which K Downloader doesn't use. Open a public or unlisted playlist instead.")
    return result


def check_video_url(raw: str) -> UrlCheck:
    parsed, result = _parse(raw)
    if parsed is None:
        return result
    host = (parsed.hostname or "").lower()
    if host in INSTAGRAM_HOSTS:
        return _check_instagram(parsed, result)
    if is_pinterest(result.url):
        return _check_pinterest(parsed, result)
    if host in YOUTUBE_HOSTS:
        path = parsed.path.strip("/")
        query = parse_qs(parsed.query)
        has_video = bool(query.get("v")) or host.endswith("youtu.be") and bool(path) or \
            path.split("/")[0] in ("shorts", "live", "embed", "v")
        if not has_video:
            if query.get("list"):
                return UrlCheck(False, result.url,
                                "This is a playlist link.")
            return UrlCheck(False, result.url, "This link doesn't point to a single video.")
    return result
