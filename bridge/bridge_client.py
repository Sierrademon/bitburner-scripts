"""
Bitburner Bridge - Client Library

Python client for interacting with the Bitburner Bridge server.
Useful for scripts, automation tools, and AI integrations.

Usage:
    from bridge_client import BridgeClient
    
    client = BridgeClient("http://localhost:8765", token="your-token")
    
    # Get game state
    state = client.get_state()
    print(f"Player: {state.player_name}, Money: ${state.money:,.2f}")
    
    # Write a script
    result = client.write_script("my-script.js", "export async function main(ns) { ... }")
    
    # Validate an action
    validation = client.validate_action("hack", {"target_server": "n00dles"})
    if validation.allowed:
        print("Action is valid!")
"""

import json
from dataclasses import dataclass
from typing import Any, Optional
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


@dataclass
class ServerInfo:
    """Information about a game server."""
    hostname: str
    ip: str
    organization: str
    money_available: float
    money_max: float
    firewall_level: int
    hacking_difficulty: int
    required_hacking_skill: int
    ports: list[dict]
    cpu_cores: int
    ram_used: int
    ram_total: int
    is_connected: bool


@dataclass
class GameSnapshot:
    """Snapshot of current game state."""
    timestamp: str
    player_name: str
    money: float
    hacking_skill: int
    bitnode: int
    servers_connected: list[dict]
    factions: list[str]
    running_scripts: list[dict]
    raw_save_keys: list[str]


@dataclass
class ValidationResult:
    """Result of action validation."""
    allowed: bool
    reason: str
    action_type: str


class BridgeClient:
    """Client for the Bitburner Bridge HTTP API."""
    
    def __init__(self, base_url: str = "http://localhost:8765", token: str = ""):
        self.base_url = base_url.rstrip("/")
        self.token = token
    
    def _request(self, method: str, path: str, data: Optional[dict] = None) -> dict:
        """Make an HTTP request to the bridge."""
        url = f"{self.base_url}{path}"
        
        headers = {
            "Content-Type": "application/json",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        
        body = json.dumps(data).encode("utf-8") if data else None
        
        req = Request(url, data=body, headers=headers, method=method)
        
        try:
            with urlopen(req) as response:
                return json.loads(response.read().decode("utf-8"))
        except HTTPError as e:
            error_body = e.read().decode("utf-8") if e.fp else ""
            raise RuntimeError(f"HTTP {e.code}: {error_body}") from e
        except URLError as e:
            raise ConnectionError(f"Cannot connect to bridge at {url}: {e.reason}") from e
    
    def health(self) -> dict:
        """Check if the bridge is running."""
        return self._request("GET", "/health")
    
    def get_state(self) -> GameSnapshot:
        """Get current game state snapshot."""
        data = self._request("GET", "/state")
        return GameSnapshot(**data)
    
    def get_servers(self) -> list[ServerInfo]:
        """Get detailed server information."""
        data = self._request("GET", "/servers")
        return [ServerInfo(**s) for s in data]
    
    def write_script(self, filename: str, content: str) -> dict:
        """Write or update a JavaScript script."""
        return self._request("POST", "/script", {
            "filename": filename,
            "content": content,
        })
    
    def list_scripts(self) -> list[dict]:
        """List all scripts in Bitburner's scripts directory."""
        return self._request("GET", "/scripts")
    
    def execute_action(self, action_type: str, params: dict, dry_run: bool = False) -> dict:
        """Execute a validated in-game action."""
        return self._request("POST", "/action", {
            "action_type": action_type,
            "params": params,
            "dry_run": dry_run,
        })
    
    def validate_action(self, action_type: str, params: dict) -> ValidationResult:
        """Validate an action without executing it."""
        data = self._request("POST", "/validate", {
            "action_type": action_type,
            "params": params,
        })
        return ValidationResult(**data)


# ---------------------------------------------------------------------------
# Convenience functions for quick usage
# ---------------------------------------------------------------------------

def quick_state(base_url: str = "http://localhost:8765", token: str = "") -> GameSnapshot:
    """Quick helper to get game state."""
    client = BridgeClient(base_url, token)
    return client.get_state()


def quick_servers(base_url: str = "http://localhost:8765", token: str = "") -> list[ServerInfo]:
    """Quick helper to get server list."""
    client = BridgeClient(base_url, token)
    return client.get_servers()


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Bitburner Bridge Client CLI")
    parser.add_argument("--url", default="http://localhost:8765", help="Bridge URL")
    parser.add_argument("--token", required=True, help="Auth token")
    parser.add_argument("command", choices=["health", "state", "servers", "scripts"], 
                        help="Command to run")
    
    args = parser.parse_args()
    client = BridgeClient(args.url, args.token)
    
    if args.command == "health":
        print(json.dumps(client.health(), indent=2))
    elif args.command == "state":
        state = client.get_state()
        print(f"Player: {state.player_name}")
        print(f"Money: ${state.money:,.2f}")
        print(f"Hacking Skill: {state.hacking_skill}")
        print(f"BitNode: {state.bitnode}")
        print(f"Factions: {', '.join(state.factions)}")
        print(f"Servers Connected: {len(state.servers_connected)}")
    elif args.command == "servers":
        servers = client.get_servers()
        for s in servers[:10]:  # Show first 10
            print(f"{s.hostname}: ${s.money_available:,.0f}/${s.money_max:,.0f} (FW {s.firewall_level})")
    elif args.command == "scripts":
        scripts = client.list_scripts()
        for s in scripts:
            print(f"{s['name']} ({s['size_bytes']} bytes, modified {s['modified']})")