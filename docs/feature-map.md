# Feature map from KVMS Pro Lite

Observed from the app's home screen and live-view screen. No camera addresses, credentials, or recordings are included here.

| Area | Visible workflow | Open project direction |
| --- | --- | --- |
| Live View | Camera and group tree beside multiple video tiles | Add camera streams and show a multi-camera grid |
| Playback | Entry point for recorded video search and playback | Later milestone, dependent on recorder support |
| Device Manager | Device setup entry point | ONVIF WS-Discovery, media profile selection, and local camera details |
| Log Query | Searchable event or operation history entry point | Local diagnostics that exclude credentials |
| Event Config | Event settings entry point | Local person/vehicle/bike events, basic zones, and privacy blur |
| Video Intercom | Intercom entry point | Out of initial scope pending a clear use case |

The screen layout is a workflow reference. Implementation uses independently written code and protocol documentation. WS-Discovery locates ONVIF devices on the local multicast network, and a selected media profile can provide the RTSP URI. Face detection and privacy blurring are implemented with local processing. Identifying or tracking people across cameras by face is excluded.
