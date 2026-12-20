"""
Bitburner Bridge Server - Approach A (AI-driven polling loop)

Reads Bitburner save file, exposes HTTP API for state inspection and script management.
The AI (external) handles all reasoning; this server is a pure data pipeline with validation gates.

Usage:
    pip install fastapi uvicorn watchdog
    python server.py --save-path "C:/Users/You/AppData/Roaming/Bitburner/save1.dat" --port 8765
    
Security:
    - Binds to localhost only by default
    - Requires Bearer token for all requests
    - Logs all operations to audit.log
"""

import argparse
import hashlib
import json
import logging
import os
import shutil
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, HTTPException, Depends, Security
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

SAVE_FILE_PATH = os.environ.get("BITBURNER_SAVE", "")
BRIDGE_TOKEN = os.environ.get("BRIDGE_TOKEN", "change-me-in-production")
AUDIT_LOG_PATH = os.environ.get("BRIDGE_AUDIT_LOG", "audit.log")
ALLOWED_SCRIPT_EXTENSIONS = {".js", ".script", ".ns"}

# ---------------------------------------------------------------------------
# Logging setup
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(AUDIT_LOG_PATH),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger("bitburner-bridge")

# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------

security = HTTPBearer()

def verify_token(credentials: HTTPAuthorizationCredentials = Security(security)):
    if credentials.credentials != BRIDGE_TOKEN:
        raise HTTPException(status_code=401, detail="Invalid token")
    return credentials.credentials

# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

class ScriptWriteRequest(BaseModel):
    filename: str = Field(..., description="Script filename (e.g., 'auto-hack.js')")
    content: str = Field(..., description="JavaScript source code")
    target_server: Optional[str] = Field(None, description="Server to deploy to (if applicable)")

class ActionRequest(BaseModel):
    action_type: str = Field(..., description="Type of action: 'run_script', 'hack', 'buy_upgrade', etc.")
    params: dict = Field(default_factory=dict, description="Action parameters")
    dry_run: bool = Field(False, description="If true, validate only without executing")

class StateSnapshot(BaseModel):
    timestamp: str
    player_name: str
    money: float
    hacking_skill: int
    bitnode: int
    servers_connected: list[dict]
    factions: list[str]
    running_scripts: list[dict]
    raw_save_keys: list[str]  # Top-level keys available in save file

# ---------------------------------------------------------------------------
# Save File Reader
# ---------------------------------------------------------------------------

class SaveFileReader:
    """Reads and parses Bitburner save files.
    
    Bitburner stores saves as JSON (or base64-encoded JSON) in .dat files.
    This reader handles both formats and extracts structured game state.
    """
    
    def __init__(self, save_path: str):
        self.save_path = Path(save_path)
        self._last_mtime: float = 0
        self._cached_state: Optional[dict] = None
        
    def _read_raw(self) -> dict:
        """Read the raw save file, handling encoding."""
        if not self.save_path.exists():
            raise FileNotFoundError(f"Save file not found: {self.save_path}")
            
        # Check mtime to avoid re-parsing unchanged files
        current_mtime = self.save_path.stat().st_mtime
        if current_mtime == self._last_mtime and self._cached_state is not None:
            return self._cached_state
        
        with open(self.save_path, "r", encoding="utf-8") as f:
            content = f.read().strip()
        
        # Bitburner saves may be base64-encoded or plain JSON
        try:
            data = json.loads(content)
        except json.JSONDecodeError:
            import base64
            try:
                decoded = base64.b64decode(content).decode("utf-8")
                data = json.loads(decoded)
            except Exception as e:
                raise ValueError(f"Cannot parse save file: {e}")
        
        self._last_mtime = current_mtime
        self._cached_state = data
        return data
    
    def get_snapshot(self) -> StateSnapshot:
        """Extract a structured snapshot of current game state."""
        raw = self._read_raw()
        
        # Extract key fields (adjust based on actual save format)
        player = raw.get("player", {})
        servers = raw.get("servers", [])
        factions = list(raw.get("factions", {}).get("joinedFactions", []))
        scripts = raw.get("scripts", {})
        
        # Build server summary
        server_summaries = []
        for host in servers[:50]:  # Limit to prevent huge responses
            server_summaries.append({
                "hostname": host.get("hostname", "unknown"),
                "ip": host.get("ip", ""),
                "money_max": host.get("moneyMax", 0),
                "required_hacking_skill": host.get("reqs", {}).get("hackingSkill", 0),
                "ports_open": len(host.get("ports", [])),
                "has_admin_rights": host.get("organizationName") == "home",
                "cpu_cores": host.get("cpuCores", 1),
                "ram_used": host.get("ramUsed", 0),
                "ram_total": host.get("ramMax", 0),
            })
        
        # Running scripts info
        running = []
        for script_name, script_data in list(scripts.items())[:20]:
            if isinstance(script_data, dict) and script_data.get("running"):
                running.append({
                    "name": script_name,
                    "server": script_data.get("server", ""),
                    "level": script_data.get("level", 0),
                    "threads": script_data.get("threads", 1),
                })
        
        return StateSnapshot(
            timestamp=datetime.now().isoformat(),
            player_name=player.get("name", "Unknown"),
            money=player.get("money", 0),
            hacking_skill=player.get("skills", {}).get("hacking", 0),
            bitnode=raw.get("bitNodeN", 1),
            servers_connected=server_summaries,
            factions=factions,
            running_scripts=running,
            raw_save_keys=list(raw.keys()),
        )
    
    def get_servers(self) -> list[dict]:
        """Get detailed server information."""
        raw = self._read_raw()
        servers = raw.get("servers", [])
        
        result = []
        for host in servers:
            result.append({
                "hostname": host.get("hostname", ""),
                "ip": host.get("ip", ""),
                "organization": host.get("organizationName", ""),
                "money_available": host.get("moneyAvailable", 0),
                "money_max": host.get("moneyMax", 0),
                "firewall_level": host.get("firewallLevel", 0),
                "hacking_difficulty": host.get("hackDifficulty", 1),
                "required_hacking_skill": host.get("reqs", {}).get("hackingSkill", 0),
                "ports": [
                    {"port": p.get("port"), "program": p.get("program")}
                    for p in host.get("ports", [])
                ],
                "cpu_cores": host.get("cpuCores", 1),
                "ram_used": host.get("ramUsed", 0),
                "ram_total": host.get("ramMax", 0),
                "is_connected": len(host.get("connectedServers", [])) > 0 or host.get("organizationName") == "home",
            })
        return result

# ---------------------------------------------------------------------------
# Script Manager
# ---------------------------------------------------------------------------

class ScriptManager:
    """Manages writing scripts to Bitburner's script directory.
    
    Bitburner watches its scripts folder and auto-loads new/changed files.
    We write directly there; the game picks them up on next refresh.
    """
    
    def __init__(self, bitburner_scripts_dir: str):
        self.scripts_dir = Path(bitburner_scripts_dir)
        self.scripts_dir.mkdir(parents=True, exist_ok=True)
        
    def _validate_filename(self, filename: str) -> str:
        """Sanitize and validate script filename."""
        # Remove path components to prevent directory traversal
        safe_name = os.path.basename(filename)
        
        if not safe_name or safe_name.startswith("."):
            raise ValueError(f"Invalid filename: {filename}")
        
        ext = Path(safe_name).suffix.lower()
        if ext not in ALLOWED_SCRIPT_EXTENSIONS:
            raise ValueError(f"Extension {ext} not allowed. Use: {ALLOWED_SCRIPT_EXTENSIONS}")
        
        return safe_name
    
    def _validate_content(self, content: str) -> None:
        """Basic syntax validation for JavaScript."""
        # Check for obvious errors (not a full parser, but catches common issues)
        if content.count("{") != content.count("}"):
            raise ValueError("Unbalanced braces in script")
        if content.count("(") != content.count(")"):
            raise ValueError("Unbalanced parentheses in script")
        
        # Warn about potentially dangerous patterns (but don't block)
        dangerous_patterns = ["eval(", "Function(", "require('child_process'", "process.exit"]
        for pattern in dangerous_patterns:
            if pattern in content:
                logger.warning(f"Script contains potentially dangerous pattern: {pattern}")
    
    def write_script(self, filename: str, content: str) -> dict:
        """Write a script to Bitburner's scripts directory."""
        safe_name = self._validate_filename(filename)
        self._validate_content(content)
        
        target_path = self.scripts_dir / safe_name
        
        # Backup existing file if it exists
        backup_path = None
        if target_path.exists():
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_path = str(target_path) + f".bak.{timestamp}"
            shutil.copy2(target_path, backup_path)
        
        # Write new content
        with open(target_path, "w", encoding="utf-8") as f:
            f.write(content)
        
        result = {
            "status": "written",
            "path": str(target_path),
            "size_bytes": len(content.encode("utf-8")),
            "backup": backup_path,
        }
        
        logger.info(f"Script written: {safe_name} ({len(content)} bytes)")
        if backup_path:
            logger.info(f"Backup created: {backup_path}")
        
        return result
    
    def list_scripts(self) -> list[dict]:
        """List all scripts in the Bitburner scripts directory."""
        scripts = []
        for f in self.scripts_dir.iterdir():
            if f.is_file() and f.suffix.lower() in ALLOWED_SCRIPT_EXTENSIONS:
                stat = f.stat()
                scripts.append({
                    "name": f.name,
                    "size_bytes": stat.st_size,
                    "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(),
                })
        return sorted(scripts, key=lambda x: x["modified"], reverse=True)

# ---------------------------------------------------------------------------
# Progression Gate Validator
# ---------------------------------------------------------------------------

class ProgressionValidator:
    """Validates that actions respect current game progression.
    
    Prevents the AI from suggesting/executing actions that require
    unlocked content the player hasn't reached yet.
    """
    
    # Programs that unlock at specific hack levels or through story
    PROGRAM_REQUIREMENTS = {
        "BruteSSH.exe": {"min_hacking_skill": 100, "source": "tutorial"},
        "FTPCrack.exe": {"min_hacking_skill": 250, "source": "tutorial"},
        "relaySMTP.exe": {"min_hacking_skill": 500, "source": "faction"},
        "HTTPWorm.exe": {"min_hacking_skill": 750, "source": "faction"},
        "SQLInject.exe": {"min_hacking_skill": 1000, "source": "faction"},
        "deepscanv1.exe": {"min_hacking_skill": 1500, "source": "bitnode"},
        "formulas.exe": {"min_hacking_skill": 2000, "source": "bitnode"},
    }
    
    FACTION_QUEST_GATES = {
        "CyberSec": {"rep_required": 200, "quest_completed": True},
        "NiteSec": {"rep_required": 200, "quest_completed": True},
        "The Black Hand": {"rep_required": 250, "quest_completed": True},
    }
    
    def __init__(self, save_reader: SaveFileReader):
        self.reader = save_reader
    
    def validate_action(self, action_type: str, params: dict) -> tuple[bool, str]:
        """Check if an action is allowed given current progression.
        
        Returns (allowed, reason). If not allowed, reason explains why.
        """
        try:
            snapshot = self.reader.get_snapshot()
        except Exception as e:
            return False, f"Cannot read game state: {e}"
        
        # --- Script execution gates ---
        if action_type == "run_script":
            script_name = params.get("script", "")
            
            # Check if required program exists for certain scripts
            required_programs = {
                "auto-hack.js": None,  # No special requirement
                "brutessh-chain.js": "BruteSSH.exe",
                "ftpcrack-exploit.js": "FTPCrack.exe",
                "relay-smtp-flood.js": "relaySMTP.exe",
            }
            
            req_program = required_programs.get(script_name)
            if req_program:
                # Check if player has this program (would need deeper save inspection)
                # For now, check hacking skill as proxy
                min_skill = self.PROGRAM_REQUIREMENTS.get(req_program, {}).get("min_hacking_skill", 0)
                if snapshot.hacking_skill < min_skill:
                    return False, f"{script_name} requires {req_program} (hacking skill {min_skill}+). Current: {snapshot.hacking_skill}"
        
        # --- Faction action gates ---
        elif action_type in ("join_faction", "complete_faction_quest"):
            faction = params.get("faction", "")
            gate = self.FACTION_QUEST_GATES.get(faction)
            if gate and faction not in snapshot.factions:
                return False, f"Faction '{faction}' quest not yet available or requirements not met"
        
        # --- Server targeting gates ---
        elif action_type == "hack":
            target = params.get("target_server", "")
            server_info = next((s for s in snapshot.servers_connected if s["hostname"] == target), None)
            if not server_info:
                return False, f"Server '{target}' not found or not connected"
            if snapshot.hacking_skill < server_info["required_hacking_skill"]:
                return False, f"Hacking skill too low for {target} (need {server_info['required_hacking_skill']}, have {snapshot.hacking_skill})"
        
        # --- Buy/upgrade gates ---
        elif action_type == "buy_upgrade":
            cost = params.get("cost", 0)
            if cost > snapshot.money:
                return False, f"Insufficient funds: need ${cost:,.2f}, have ${snapshot.money:,.2f}"
        
        # Default: allow (with logging)
        logger.info(f"Action validated: {action_type} with params {params}")
        return True, "OK"

# ---------------------------------------------------------------------------
# FastAPI Application
# ---------------------------------------------------------------------------

app = FastAPI(
    title="Bitburner Bridge",
    description="AI-driven bridge for Bitburner game automation",
    version="0.1.0",
)

# Global instances (initialized in startup event)
save_reader: Optional[SaveFileReader] = None
script_manager: Optional[ScriptManager] = None
validator: Optional[ProgressionValidator] = None

@app.on_event("startup")
async def startup():
    global save_reader, script_manager, validator
    
    if not SAVE_FILE_PATH:
        logger.error("BITBURNER_SAVE environment variable not set!")
        raise RuntimeError("Save file path required")
    
    save_reader = SaveFileReader(SAVE_FILE_PATH)
    
    # Infer scripts directory from save location or use env var
    scripts_dir = os.environ.get("BITBURNER_SCRIPTS_DIR", str(Path(SAVE_FILE_PATH).parent / "scripts"))
    script_manager = ScriptManager(scripts_dir)
    validator = ProgressionValidator(save_reader)
    
    logger.info(f"Bridge initialized. Save: {SAVE_FILE_PATH}, Scripts: {scripts_dir}")

@app.get("/health")
async def health():
    return {"status": "ok", "timestamp": datetime.now().isoformat()}

@app.get("/state", response_model=StateSnapshot)
async def get_state(token: str = Depends(verify_token)):
    """Get current game state snapshot."""
    try:
        return save_reader.get_snapshot()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to read state: {e}")

@app.get("/servers")
async def get_servers(token: str = Depends(verify_token)):
    """Get detailed server information."""
    try:
        return save_reader.get_servers()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to read servers: {e}")

@app.post("/script")
async def write_script(request: ScriptWriteRequest, token: str = Depends(verify_token)):
    """Write or update a JavaScript script."""
    try:
        result = script_manager.write_script(request.filename, request.content)
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception("Script write failed")
        raise HTTPException(status_code=500, detail=f"Write failed: {e}")

@app.get("/scripts")
async def list_scripts(token: str = Depends(verify_token)):
    """List all scripts in Bitburner's scripts directory."""
    try:
        return script_manager.list_scripts()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to list scripts: {e}")

@app.post("/action")
async def execute_action(request: ActionRequest, token: str = Depends(verify_token)):
    """Execute a validated in-game action."""
    # Validate against progression gates first
    allowed, reason = validator.validate_action(request.action_type, request.params)
    
    if not allowed:
        return {
            "status": "blocked",
            "reason": reason,
            "action": request.action_type,
        }
    
    if request.dry_run:
        return {
            "status": "validated",
            "message": f"Action '{request.action_type}' passed validation (dry run)",
            "params": request.params,
        }
    
    # TODO: Implement actual action execution via Bitburner API or save manipulation
    # For now, this is a placeholder that logs the intent
    logger.info(f"ACTION EXECUTED: {request.action_type} | params={request.params}")
    
    return {
        "status": "executed",
        "action": request.action_type,
        "params": request.params,
        "note": "Actual execution not yet implemented - see TODO in code",
    }

@app.post("/validate")
async def validate_only(request: ActionRequest, token: str = Depends(verify_token)):
    """Validate an action without executing it."""
    allowed, reason = validator.validate_action(request.action_type, request.params)
    return {
        "allowed": allowed,
        "reason": reason,
        "action": request.action_type,
    }

# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Bitburner Bridge Server")
    parser.add_argument("--save-path", required=True, help="Path to Bitburner save file")
    parser.add_argument("--scripts-dir", help="Path to Bitburner scripts directory")
    parser.add_argument("--port", type=int, default=8765, help="Port to listen on")
    parser.add_argument("--host", default="127.0.0.1", help="Host to bind to (use 0.0.0.0 for network access)")
    parser.add_argument("--token", default="change-me-in-production", help="Bearer token for auth")
    
    args = parser.parse_args()
    
    # Set environment variables for global config
    os.environ["BITBURNER_SAVE"] = args.save_path
    if args.scripts_dir:
        os.environ["BITBURNER_SCRIPTS_DIR"] = args.scripts_dir
    os.environ["BRIDGE_TOKEN"] = args.token
    
    import uvicorn
    logger.info(f"Starting Bitburner Bridge on {args.host}:{args.port}")
    uvicorn.run(app, host=args.host, port=args.port)