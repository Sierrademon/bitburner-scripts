# Bitburner Bridge

AI-driven bridge for [Bitburner](https://github.com/danielyxie/bitburner) — reads game state from save file, exposes HTTP API for script management and progression-aware automation.

## Architecture

```
┌─────────────┐     HTTP/JSON      ┌──────────────────┐     File I/O      ┌──────────────┐
│  AI (Me)    │ ◄──────────────► │  Bridge Server   │ ◄────────────► │ Bitburner    │
│  (reasoning)│                   │  (data pipeline) │                 │  (game)      │
└─────────────┘                   └──────────────────┘                 └──────────────┘
```

**Approach A**: The bridge is a pure data pipeline. All reasoning happens externally with the AI. The bridge validates actions against progression gates but doesn't make strategic decisions.

## Features

- **Read game state**: Parse Bitburner save files (JSON or base64-encoded)
- **Server inventory**: List all connected servers with stats, ports, requirements
- **Script management**: Write/update JS scripts in Bitburner's scripts directory
- **Progression gates**: Validate actions against current unlock state before execution
- **Audit logging**: Every operation logged to `audit.log`
- **Token auth**: Bearer token required for all endpoints
- **Localhost-only**: Binds to 127.0.0.1 by default (configurable)

## Quick Start

### Prerequisites

```bash
pip install fastapi uvicorn watchdog
```

### Run the server

```bash
python bridge/server.py \
  --save-path "C:/Users/YourName/AppData/Roaming/Bitburner/save1.dat" \
  --scripts-dir "C:/Users/YourName/Documents/Bitburner/scripts" \
  --port 8765 \
  --token "your-secret-token-here"
```

Or use environment variables:

```bash
export BITBURNER_SAVE="C:/Users/YourName/AppData/Roaming/Bitburner/save1.dat"
export BITBURNER_SCRIPTS_DIR="C:/Users/YourName/Documents/Bitburner/scripts"
export BRIDGE_TOKEN="your-secret-token-here"
python bridge/server.py --save-path "$BITBURNER_SAVE"
```

### Test it

```bash
# Health check (no auth needed)
curl http://localhost:8765/health

# Get game state (requires token)
curl -H "Authorization: Bearer your-secret-token-here" \
  http://localhost:8765/state

# List servers
curl -H "Authorization: Bearer your-secret-token-here" \
  http://localhost:8765/servers

# Write a script
curl -X POST \
  -H "Authorization: Bearer your-secret-token-here" \
  -H "Content-Type: application/json" \
  -d '{"filename": "auto-hack.js", "content": "// Auto hack script\nexport async function main(ns) { ... }"}' \
  http://localhost:8765/script

# Validate an action (dry run)
curl -X POST \
  -H "Authorization: Bearer your-secret-token-here" \
  -H "Content-Type: application/json" \
  -d '{"action_type": "hack", "params": {"target_server": "n00dles"}, "dry_run": true}' \
  http://localhost:8765/action
```

## API Endpoints

| Method | Endpoint | Description | Auth |
|--------|----------|-------------|------|
| GET | `/health` | Health check | No |
| GET | `/state` | Full game state snapshot | Yes |
| GET | `/servers` | Detailed server info | Yes |
| POST | `/script` | Write/update JS script | Yes |
| GET | `/scripts` | List all scripts | Yes |
| POST | `/action` | Execute validated action | Yes |
| POST | `/validate` | Validate without executing | Yes |

## Progression Gates

The bridge prevents out-of-order actions by checking:

- **Hacking skill requirements** for programs (BruteSSH, FTPCrack, etc.)
- **Faction quest completion** before joining or doing faction work
- **Server connectivity** before targeting
- **Sufficient funds** before purchases

Blocked actions return a clear reason explaining what's missing.

## Security Notes

- **Never expose this to the internet.** Bind to localhost only unless you know what you're doing.
- **Use a strong token.** Don't leave the default `change-me-in-production`.
- **Review audit logs.** Check `audit.log` periodically to see what was done.
- **Scripts are validated** for basic syntax errors and dangerous patterns, but this isn't a sandbox — review AI-generated code before running it in-game.

## Finding Your Save File

Bitburner saves are typically at:
- **Windows**: `%APPDATA%/Bitburner/save1.dat` (or `save2.dat`, etc.)
- **Linux/macOS**: `~/.config/Bitburner/save1.dat`

If you're using the browser version, check your browser's local storage or IndexedDB instead.

## Roadmap

- [ ] Implement actual action execution (currently logs intent only)
- [ ] Add WebSocket support for real-time state streaming
- [ ] Support multiple save slots
- [ ] Add game event detection (faction invites, BitNode milestones)
- [ ] Create companion CLI tool for quick queries
- [ ] Add unit tests

## License

MIT — see LICENSE file

## Related

- [Bitburner](https://github.com/danielyxie/bitburner) — The game itself
- [bitburner-scripts](https://github.com/Sierrademon/bitburner-scripts) — My working Bitburner scripts collection