# Bitburner Bridge - Quick Start Guide

Get the bridge running on your Windows machine in 5 minutes.

## Step 1: Install Python Dependencies

Open PowerShell or Command Prompt and run:

```powershell
cd path\to\bitburner-scripts
pip install -r bridge/requirements.txt
```

## Step 2: Find Your Save File

Bitburner saves are typically at:
- **Steam version**: `%APPDATA%/Bitburner/save1.dat`
- **Browser version**: Check browser DevTools → Application → Local Storage / IndexedDB

To find it quickly in PowerShell:
```powershell
Get-ChildItem -Path $env:APPDATA -Recurse -Filter "save*.dat" | Where-Object { $_.FullName -like "*Bitburner*" }
```

## Step 3: Start the Bridge Server

```powershell
python bridge/server.py `
  --save-path "$env:APPDATA/Bitburner/save1.dat" `
  --port 8765 `
  --token "my-secret-token-123"
```

You should see:
```
2024-12-20 16:30:00 [INFO] Bridge initialized. Save: C:/Users/You/AppData/Roaming/Bitburner/save1.dat, Scripts: ...
2024-12-20 16:30:00 [INFO] Starting Bitburner Bridge on 127.0.0.1:8765
INFO:     Uvicorn running on http://127.0.0.1:8765 (Press CTRL+C to quit)
```

## Step 4: Test It

Open a **new** PowerShell window and run:

```powershell
# Health check (no auth needed)
curl http://localhost:8765/health

# Get game state (requires token)
curl -H "Authorization: Bearer my-secret-token-123" http://localhost:8765/state

# List servers
curl -H "Authorization: Bearer my-secret-token-123" http://localhost:8765/servers
```

If you get JSON back with your player name and money, it's working! 🎉

## Step 5: Use the Client Library

For easier interaction, use the Python client:

```python
from bridge.bridge_client import BridgeClient

client = BridgeClient("http://localhost:8765", token="my-secret-token-123")

# Get state
state = client.get_state()
print(f"Player: {state.player_name}, Money: ${state.money:,.2f}")

# List servers
servers = client.get_servers()
for s in servers[:5]:
    print(f"{s.hostname}: ${s.money_available:,.0f}")

# Write a script
client.write_script("test.js", "export async function main(ns) { ns.tprint('Hello!'); }")
```

Or use the CLI:
```powershell
python bridge/bridge_client.py --url http://localhost:8765 --token my-secret-token-123 state
```

## Troubleshooting

### "Save file not found"
- Double-check the path in Step 2
- Make sure Bitburner has saved at least once (play for a minute first)
- Try using full absolute path instead of environment variables

### "Invalid token"
- Make sure the `--token` value matches what you're sending in the header
- Token is case-sensitive

### "Connection refused"
- Check that the server is still running (look at the original PowerShell window)
- Verify the port isn't blocked by firewall
- Try `netstat -an | findstr 8765` to see if it's listening

### Scripts aren't appearing in-game
- Check that `--scripts-dir` points to Bitburner's actual scripts folder
- Default is usually next to the save file, but verify in Bitburner settings
- Refresh the game (F5 or reload) after writing scripts

## Next Steps

Once the bridge is running:
1. I can query your state via the API
2. Suggest script improvements based on current progression
3. Help automate routine tasks while you focus on story/progression
4. All actions are logged to `audit.log` for review

## Security Reminder

- **Never expose this to the internet** — it's designed for localhost only
- **Use a strong token** — don't leave defaults
- **Review audit logs** — check what was done periodically
- **This is experimental** — back up your save before using automation tools