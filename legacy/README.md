# Legacy versions

Earlier versions of Focus Pomodoro, kept for reference. They aren't maintained or tested, and nothing
in `src/` depends on them.

| Folder | What it was |
|---|---|
| `electron/` | First prototype, an Electron app (`npm install && npm start`). |
| `docker-web/` | 1.x: Python API server + web dashboard run with Docker Compose (`docker compose up -d`, then http://localhost:8080). |
| `desktop-widget-v1/` | The per-user floating widget that talked to the Docker server. |

The current app can still import data from a running Docker version: *Shortcuts & data → Copy data
from the old Docker version*.
