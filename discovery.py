from __future__ import annotations

import socket
import time
import uuid
from urllib.parse import unquote, urlsplit, urlunsplit

from defusedxml import ElementTree

MULTICAST_GROUP = "239.255.255.250"
MULTICAST_PORT = 3702
WSA = "http://schemas.xmlsoap.org/ws/2004/08/addressing"
WSD = "http://schemas.xmlsoap.org/ws/2005/04/discovery"


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def safe_endpoint(raw: str) -> tuple[str, str] | None:
    parsed = urlsplit(raw)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return None
    host = parsed.hostname
    if parsed.port:
        host = f"{host}:{parsed.port}"
    endpoint = urlunsplit((parsed.scheme, host, parsed.path, "", ""))
    return host, endpoint


def decode_scope(scopes: str, kind: str) -> str | None:
    prefix = f"onvif://www.onvif.org/{kind}/"
    for scope in scopes.split():
        if scope.lower().startswith(prefix):
            return unquote(scope[len(prefix):])
    return None


def discover_onvif(timeout_seconds: float = 2.5) -> list[dict[str, str | None]]:
    message_id = f"urn:uuid:{uuid.uuid4()}"
    probe = f'''<?xml version="1.0" encoding="UTF-8"?>
<e:Envelope xmlns:e="http://www.w3.org/2003/05/soap-envelope"
 xmlns:w="{WSA}" xmlns:d="{WSD}" xmlns:dn="http://www.onvif.org/ver10/network/wsdl">
 <e:Header><w:MessageID>{message_id}</w:MessageID><w:To>urn:schemas-xmlsoap-org:ws:2005:04:discovery</w:To><w:Action>{WSD}/Probe</w:Action></e:Header>
 <e:Body><d:Probe><d:Types>dn:NetworkVideoTransmitter</d:Types></d:Probe></e:Body>
</e:Envelope>'''.encode("utf-8")
    found: dict[str, dict[str, str | None]] = {}
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("", 0))
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
        sock.sendto(probe, (MULTICAST_GROUP, MULTICAST_PORT))
        deadline = time.monotonic() + timeout_seconds
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            sock.settimeout(min(0.25, remaining))
            try:
                response, _sender = sock.recvfrom(65535)
            except TimeoutError:
                continue
            try:
                root = ElementTree.fromstring(response)
            except Exception:
                continue
            xaddrs = ""
            scopes = ""
            endpoint_id = ""
            for item in root.iter():
                name = local_name(item.tag)
                if name == "XAddrs" and item.text:
                    xaddrs = item.text.strip()
                elif name == "Scopes" and item.text:
                    scopes = item.text.strip()
                elif name == "Address" and item.text and not endpoint_id:
                    endpoint_id = item.text.strip()
            candidate = next((safe_endpoint(value) for value in xaddrs.split() if safe_endpoint(value)), None)
            if candidate is None:
                continue
            host, endpoint = candidate
            key = endpoint_id or endpoint
            found[key] = {
                "host": host,
                "endpoint": endpoint,
                "name": decode_scope(scopes, "name"),
                "hardware": decode_scope(scopes, "hardware"),
            }
    return sorted(found.values(), key=lambda device: (device["name"] or device["host"]).lower())
