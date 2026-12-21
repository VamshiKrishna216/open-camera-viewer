from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from threading import Lock, Timer
from urllib.parse import quote, urlsplit, urlunsplit

from onvif import CacheMode, ONVIFClient

PENDING_TTL_SECONDS = 300


@dataclass
class PendingDevice:
    client: ONVIFClient
    profiles: dict[str, tuple[object, str]]
    host: str
    username: str
    password: str
    expires_at: float


_pending: dict[str, PendingDevice] = {}
_pending_lock = Lock()


def cancel_pending(pending_id: str) -> None:
    with _pending_lock:
        _pending.pop(pending_id, None)


def _profile_summary(profile: object) -> tuple[str, dict]:
    token = str(getattr(profile, "token", ""))
    if not token:
        raise ValueError("ONVIF profile has no token")
    name = str(getattr(profile, "Name", "Stream profile"))
    config = getattr(profile, "VideoEncoderConfiguration", None)
    resolution = getattr(config, "Resolution", None) if config else None
    width = getattr(resolution, "Width", None) if resolution else None
    height = getattr(resolution, "Height", None) if resolution else None
    return token, {"token": token, "name": name, "width": width, "height": height}


def get_profiles(host: str, port: int, username: str, password: str, use_https: bool) -> tuple[str, list[dict]]:
    client = ONVIFClient(
        host=host,
        port=port,
        username=username or None,
        password=password or None,
        use_https=use_https,
        verify_ssl=use_https,
        timeout=6,
        cache=CacheMode.MEM,
        capture_xml=False,
    )
    profiles = client.media().GetProfiles()
    if not profiles:
        raise ValueError("The device did not return any media profiles")
    pending_id = str(uuid.uuid4())
    summaries: list[dict] = []
    stored_profiles: dict[str, tuple[object, str]] = {}
    for profile in profiles:
        token, summary = _profile_summary(profile)
        summaries.append(summary)
        stored_profiles[token] = (profile, summary["name"])
    with _pending_lock:
        _expire_pending()
        _pending[pending_id] = PendingDevice(
            client=client,
            profiles=stored_profiles,
            host=host,
            username=username,
            password=password,
            expires_at=time.monotonic() + PENDING_TTL_SECONDS,
        )
    timer = Timer(PENDING_TTL_SECONDS, cancel_pending, args=(pending_id,))
    timer.daemon = True
    timer.start()
    return pending_id, summaries


def _expire_pending() -> None:
    now = time.monotonic()
    for pending_id in [key for key, value in _pending.items() if value.expires_at < now]:
        _pending.pop(pending_id, None)


def stream_for_profile(pending_id: str, profile_token: str) -> tuple[str, str, str]:
    with _pending_lock:
        _expire_pending()
        pending = _pending.get(pending_id)
    if pending is None:
        raise ValueError("ONVIF session expired. Re-enter the device details and try again.")
    profile = pending.profiles.get(profile_token)
    if profile is None:
        raise ValueError("Unknown stream profile")
    _, profile_name = profile
    stream = pending.client.media().GetStreamUri(
        ProfileToken=profile_token,
        StreamSetup={"Stream": "RTP-Unicast", "Transport": {"Protocol": "RTSP"}},
    )
    uri = str(getattr(stream, "Uri", ""))
    parsed = urlsplit(uri)
    if parsed.scheme not in {"rtsp", "rtsps"} or not parsed.hostname:
        raise ValueError("The device did not return an RTSP stream URI")
    hostname = parsed.hostname
    if ":" in hostname and not hostname.startswith("["):
        hostname = f"[{hostname}]"
    netloc = hostname + (f":{parsed.port}" if parsed.port else "")
    if pending.username or pending.password:
        netloc = f"{quote(pending.username, safe='')}:{quote(pending.password, safe='')}@{netloc}"
    source = urlunsplit((parsed.scheme, netloc, parsed.path, parsed.query, ""))
    cancel_pending(pending_id)
    return source, profile_name, pending.host
