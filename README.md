# Open Camera Viewer

A local-first open-source viewer for IP cameras and camera channels exposed by DVRs and NVRs. The first milestone connects to RTSP/RTSPS streams and displays live video in a simple multi-camera grid.

The project is independent and is not affiliated with CP Plus or any camera vendor.

## Current prototype

- Add a named RTSP or RTSPS stream.
- Display live streams as a two-column grid.
- Remove a stream and release its video connection.
- Keep stream URLs in process memory. URLs are never returned by the camera list API.
- Blur detected faces in the live preview on this device.
- Optionally detect people, vehicles, and bikes with the OpenVINO model described in [models/README.md](models/README.md).
- Show local detection events with a full-frame or center-area filter. Events are held in memory and no snapshots are saved.
- Discover ONVIF devices, list their media profiles, and connect a selected RTSP profile.

ONVIF WS-Discovery works on the local multicast network. You can enter camera credentials to read stream profiles and start a selected RTSP feed. Credentials are held in memory for the short profile-selection step and then remain in the camera session's memory only. Playback, persistent encrypted credential storage, and broader multi-channel DVR/NVR setup are planned work. Identity matching or face recognition across surveillance feeds is out of scope. Profile T is the planned interoperability target because ONVIF recommends it as Profile S's successor.

This is an early prototype. Use it only on a trusted local machine. The server binds to localhost by default and has no user authentication. Do not expose it to a network or the internet.

## Run locally

Requires Python 3.10 or newer and a working OpenCV FFmpeg build for RTSP input.

```powershell
cd open-camera-viewer
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn server:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000 in a browser. Use **Find ONVIF cameras** to look for devices on the same subnet. Discovery can be blocked by Wi-Fi client isolation, firewalls, or multicast settings. Select **Connect ONVIF**, enter the device's ONVIF credentials, and choose a stream profile. If ONVIF is unavailable, add a full RTSP stream URL manually. DVR/NVR channel profile support varies by vendor and model.

## Privacy and handling

Camera streams and credentials remain on the machine running the app. Camera URLs and ONVIF credentials are held in memory and are cleared when a camera is removed or the process exits. ONVIF profile-selection sessions expire after five minutes. The ONVIF client uses memory-only WSDL caching. Do not paste stream URLs or credentials into screenshots, issue reports, or public logs. The prototype does not yet encrypt persistent credentials because it does not persist them.

## Roadmap

1. Validate common RTSP camera and NVR channel streams.
2. Add ONVIF discovery and camera metadata.
3. Add reconnect controls, stream health, and resource limits.
4. Add more flexible drawn detection zones.
5. Add event filters, retention settings, and playback support across compatible recorders.

See [docs/feature-map.md](docs/feature-map.md) for the initial feature map.
