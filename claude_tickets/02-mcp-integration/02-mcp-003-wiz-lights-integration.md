# 02-mcp-003: WiZ Smart Lights MCP Integration

**Status:** 🔵 FUTURE / OPTIONAL  
**Priority:** P3 (after core dev features)  
**Effort:** 4-6 hours  
**Dependencies:** 00-backend-001 (FastAPI), 00-backend-002 (OpenRouter), 00-mcp-001 (Desktop Commander for MCP patterns)

---

## Overview

Create a custom MCP server that enables Margot to control WiZ smart lights via local UDP protocol. This demonstrates physical world integration and opens up home automation capabilities while showcasing the power of MCP orchestration.

**Key Insight:** WiZ bulbs use a simple UDP JSON protocol on port 38899, requiring no cloud authentication or OAuth. This makes them perfect for local, low-latency control.

---

## Why WiZ Integration?

**Immediate Value:**
- ✅ **Tangible demo** - Control real hardware with natural language
- ✅ **Local-first** - No cloud dependencies, instant response
- ✅ **Simple protocol** - UDP JSON packets (easy to implement)
- ✅ **Orchestration showcase** - Combine with other MCPs for scenes

**Strategic Value:**
- Opens **physical world integration** category
- Enables **home automation workflows**
- Demonstrates **MCP extensibility**
- Proves **real-world applicability**

**Examples:**
```
User: "Turn off the desk lamp"
User: "Set bedroom lights to warm 20%"
User: "I'm going to bed" → Automated evening routine
User: "Focus mode" → Bright white lights + close notifications
```

---

## Architecture

### System Diagram
```
┌─────────────────────────────────────┐
│   Margot Backend (FastAPI)          │
│   - MCP Manager                     │
│   - Tool Registry                   │
└─────────────────────────────────────┘
            │
            │ stdio (JSON-RPC)
            ▼
┌─────────────────────────────────────┐
│   WiZ Lights MCP Server (Python)    │
│   - Device registry                 │
│   - UDP command sender              │
│   - Discovery service               │
│   - State management                │
└─────────────────────────────────────┘
            │
            │ UDP :38899 (Local LAN)
            ▼
┌─────────────────────────────────────┐
│   WiZ Smart Bulbs                   │
│   - Desk lamp (192.168.1.27)       │
│   - Bedroom strip (192.168.1.35)   │
│   - Office lights (...)             │
└─────────────────────────────────────┘
```

### WiZ Protocol Basics
- **Port:** UDP 38899
- **Format:** JSON messages
- **Methods:** 
  - `setPilot` - Control state (on/off, brightness, color, temp)
  - `getPilot` - Read current state
  - `getSystemConfig` - Discovery and device info
- **No authentication required** (local network only)

---

## Available Tools

### Core Control
- `set_light_state` - Turn on/off, set brightness/color/temperature
- `get_light_state` - Read current state of a light
- `discover_lights` - Find WiZ devices on local network
- `list_devices` - Show registered devices

### Advanced Control
- `create_scene` - Save light configurations as scenes
- `activate_scene` - Apply a saved scene
- `set_group_state` - Control multiple lights (e.g., "office lights")
- `pulse_light` - Flash a light (notification indicator)

---

## Implementation

### 1. Project Setup

```bash
# Create MCP server directory
mkdir -p margot-backend/mcp_servers/wiz_lights
cd margot-backend/mcp_servers/wiz_lights

# Create virtual environment
python -m venv venv
source venv/bin/activate  # or `venv\Scripts\activate` on Windows

# Install dependencies
pip install fastmcp pywizlight --break-system-packages

# Create server file
touch server.py
```

### 2. Device Registry

```python
# wiz_mcp/device_registry.py
import json
from pathlib import Path
from typing import Dict, Optional

class DeviceRegistry:
    """Manage WiZ device mappings (name -> IP)"""
    
    def __init__(self, registry_path: str = "devices.json"):
        self.registry_path = Path(registry_path)
        self.devices: Dict[str, dict] = self._load()
    
    def _load(self) -> Dict[str, dict]:
        """Load device registry from disk"""
        if self.registry_path.exists():
            with open(self.registry_path) as f:
                return json.load(f)
        return {}
    
    def _save(self):
        """Persist registry to disk"""
        with open(self.registry_path, 'w') as f:
            json.dump(self.devices, f, indent=2)
    
    def add_device(self, name: str, ip: str, room: str = None):
        """Register a new device"""
        self.devices[name.lower()] = {
            "ip": ip,
            "room": room,
            "aliases": []
        }
        self._save()
    
    def get_ip(self, name: str) -> Optional[str]:
        """Get IP for a device by name or alias"""
        name_lower = name.lower()
        
        # Direct match
        if name_lower in self.devices:
            return self.devices[name_lower]["ip"]
        
        # Alias match
        for device_name, info in self.devices.items():
            if name_lower in info.get("aliases", []):
                return info["ip"]
        
        return None
    
    def get_room_devices(self, room: str) -> list[str]:
        """Get all device IPs in a room"""
        room_lower = room.lower()
        return [
            info["ip"]
            for info in self.devices.values()
            if info.get("room", "").lower() == room_lower
        ]
    
    def list_devices(self) -> Dict[str, dict]:
        """Get all registered devices"""
        return self.devices
```

### 3. WiZ Controller

```python
# wiz_mcp/controller.py
import asyncio
import socket
import json
from typing import Optional
from pywizlight import wizlight, PilotBuilder, discovery

class WizController:
    """Control WiZ lights via UDP protocol"""
    
    @staticmethod
    async def set_light_state(
        ip: str,
        power: str,
        brightness: Optional[int] = None,
        color: Optional[str] = None,
        temperature_kelvin: Optional[int] = None
    ) -> dict:
        """
        Control a WiZ light
        
        Args:
            ip: Device IP address
            power: "on" or "off"
            brightness: 10-100 (optional)
            color: Hex color like "#00aaff" (optional)
            temperature_kelvin: 2000-6500 (optional, mutually exclusive with color)
        """
        light = wizlight(ip)
        
        try:
            if power == "off":
                await light.turn_off()
                return {
                    "success": True,
                    "ip": ip,
                    "state": "off"
                }
            
            # Build pilot for "on" state
            pilot_args = {}
            
            if brightness is not None:
                pilot_args["brightness"] = brightness
            
            if color:
                # Parse hex color
                h = color.lstrip("#")
                r, g, b = tuple(int(h[i:i+2], 16) for i in (0, 2, 4))
                pilot_args["rgb"] = (r, g, b)
                
            elif temperature_kelvin is not None:
                pilot_args["colortemp"] = temperature_kelvin
            
            pilot = PilotBuilder(**pilot_args)
            await light.turn_on(pilot)
            
            return {
                "success": True,
                "ip": ip,
                "state": "on",
                "brightness": brightness,
                "color": color,
                "temperature_kelvin": temperature_kelvin
            }
            
        except Exception as e:
            return {
                "success": False,
                "ip": ip,
                "error": str(e)
            }
    
    @staticmethod
    async def get_light_state(ip: str) -> dict:
        """Get current state of a light"""
        light = wizlight(ip)
        
        try:
            state = await light.updateState()
            
            return {
                "success": True,
                "ip": ip,
                "power": "on" if state.get_state() else "off",
                "brightness": state.get_brightness(),
                "color_temp": state.get_colortemp(),
                "rgb": state.get_rgb() if state.get_rgb() else None
            }
        except Exception as e:
            return {
                "success": False,
                "ip": ip,
                "error": str(e)
            }
    
    @staticmethod
    async def discover_lights(timeout: int = 3) -> list[dict]:
        """
        Discover WiZ lights on local network
        
        Args:
            timeout: Discovery timeout in seconds
        """
        try:
            bulbs = await discovery.discover_lights(broadcast_space="255.255.255.255")
            
            devices = []
            for bulb in bulbs:
                try:
                    state = await bulb.updateState()
                    devices.append({
                        "ip": bulb.ip,
                        "mac": bulb.mac,
                        "state": "on" if state.get_state() else "off",
                        "brightness": state.get_brightness()
                    })
                except:
                    devices.append({
                        "ip": bulb.ip,
                        "mac": bulb.mac,
                        "state": "unknown"
                    })
            
            return devices
            
        except Exception as e:
            return {"error": str(e), "devices": []}
    
    @staticmethod
    async def pulse_light(ip: str, count: int = 3, interval: float = 0.5) -> dict:
        """Flash a light (notification indicator)"""
        light = wizlight(ip)
        
        try:
            # Get current state
            current_state = await light.updateState()
            was_on = current_state.get_state()
            
            # Pulse
            for _ in range(count):
                await light.turn_off()
                await asyncio.sleep(interval)
                await light.turn_on()
                await asyncio.sleep(interval)
            
            # Restore original state
            if not was_on:
                await light.turn_off()
            
            return {
                "success": True,
                "ip": ip,
                "pulses": count
            }
        except Exception as e:
            return {
                "success": False,
                "ip": ip,
                "error": str(e)
            }
```

### 4. FastMCP Server

```python
# wiz_mcp/server.py
from fastmcp import FastMCP
from device_registry import DeviceRegistry
from controller import WizController
import asyncio

mcp = FastMCP("WiZ Lights")

# Initialize registry
registry = DeviceRegistry("wiz_devices.json")
controller = WizController()

# === CORE TOOLS ===

@mcp.tool()
async def set_light_state(
    device: str,
    power: str,
    brightness: int | None = None,
    color: str | None = None,
    temperature_kelvin: int | None = None
) -> dict:
    """
    Control a WiZ smart light on the local network.
    
    Args:
        device: Friendly device name (e.g., "desk lamp", "bedroom strip")
        power: "on" or "off"
        brightness: Brightness level 10-100 (optional)
        color: Hex color like "#00aaff" or CSS color name (optional)
        temperature_kelvin: Color temperature 2000-6500K (optional, exclusive with color)
    
    Examples:
        - Turn off: device="desk lamp", power="off"
        - Dim: device="bedroom strip", power="on", brightness=20
        - Warm light: device="office", power="on", temperature_kelvin=2700
        - Color: device="accent", power="on", color="#ff00aa"
    """
    # Resolve device name to IP
    ip = registry.get_ip(device)
    if not ip:
        return {
            "success": False,
            "error": f"Unknown device: {device}. Use list_devices to see registered devices."
        }
    
    # Validate parameters
    if power not in ["on", "off"]:
        return {"success": False, "error": "Power must be 'on' or 'off'"}
    
    if brightness is not None and not (10 <= brightness <= 100):
        return {"success": False, "error": "Brightness must be 10-100"}
    
    if temperature_kelvin is not None and not (2000 <= temperature_kelvin <= 6500):
        return {"success": False, "error": "Temperature must be 2000-6500K"}
    
    if color and temperature_kelvin:
        return {"success": False, "error": "Cannot set both color and temperature"}
    
    # Execute command
    result = await controller.set_light_state(
        ip=ip,
        power=power,
        brightness=brightness,
        color=color,
        temperature_kelvin=temperature_kelvin
    )
    
    result["device"] = device
    return result

@mcp.tool()
async def get_light_state(device: str) -> dict:
    """
    Get the current state of a WiZ light.
    
    Args:
        device: Friendly device name
    
    Returns:
        Current power, brightness, color temperature, and RGB values
    """
    ip = registry.get_ip(device)
    if not ip:
        return {"success": False, "error": f"Unknown device: {device}"}
    
    result = await controller.get_light_state(ip)
    result["device"] = device
    return result

@mcp.tool()
async def discover_lights(timeout: int = 3) -> dict:
    """
    Discover WiZ lights on the local network.
    
    Args:
        timeout: Discovery timeout in seconds (default: 3)
    
    Returns:
        List of discovered devices with IP, MAC, and current state
    """
    devices = await controller.discover_lights(timeout)
    return {
        "success": True,
        "discovered": len(devices),
        "devices": devices
    }

@mcp.tool()
def list_devices() -> dict:
    """
    List all registered WiZ devices.
    
    Returns:
        Dictionary of device names and their configuration
    """
    devices = registry.list_devices()
    return {
        "success": True,
        "count": len(devices),
        "devices": devices
    }

@mcp.tool()
def register_device(
    name: str,
    ip: str,
    room: str | None = None,
    aliases: list[str] | None = None
) -> dict:
    """
    Register a new WiZ device in the registry.
    
    Args:
        name: Friendly name (e.g., "desk lamp")
        ip: IP address (e.g., "192.168.1.27")
        room: Optional room name for grouping
        aliases: Optional list of alternative names
    
    Examples:
        - register_device("desk lamp", "192.168.1.27", room="office")
        - register_device("bedroom strip", "192.168.1.35", aliases=["bedroom", "bed"])
    """
    registry.add_device(name, ip, room)
    
    if aliases:
        device = registry.devices[name.lower()]
        device["aliases"] = aliases
        registry._save()
    
    return {
        "success": True,
        "device": name,
        "ip": ip,
        "room": room
    }

# === ADVANCED TOOLS ===

@mcp.tool()
async def set_room_state(
    room: str,
    power: str,
    brightness: int | None = None,
    color: str | None = None,
    temperature_kelvin: int | None = None
) -> dict:
    """
    Control all lights in a room simultaneously.
    
    Args:
        room: Room name (e.g., "office", "bedroom")
        power: "on" or "off"
        brightness: Optional brightness 10-100
        color: Optional hex color
        temperature_kelvin: Optional color temperature
    """
    ips = registry.get_room_devices(room)
    
    if not ips:
        return {
            "success": False,
            "error": f"No devices found in room: {room}"
        }
    
    # Control all devices in parallel
    tasks = [
        controller.set_light_state(ip, power, brightness, color, temperature_kelvin)
        for ip in ips
    ]
    
    results = await asyncio.gather(*tasks)
    
    return {
        "success": True,
        "room": room,
        "devices_controlled": len(results),
        "results": results
    }

@mcp.tool()
async def pulse_light(
    device: str,
    count: int = 3,
    interval: float = 0.5
) -> dict:
    """
    Flash a light for notifications.
    
    Args:
        device: Device name
        count: Number of flashes (default: 3)
        interval: Seconds between flashes (default: 0.5)
    
    Use cases:
        - Notification indicator
        - Find device in physical space
        - Alert/reminder
    """
    ip = registry.get_ip(device)
    if not ip:
        return {"success": False, "error": f"Unknown device: {device}"}
    
    result = await controller.pulse_light(ip, count, interval)
    result["device"] = device
    return result

# Run the MCP server
if __name__ == "__main__":
    mcp.run(transport="stdio")
```

### 5. Initial Device Registry

```json
// wiz_devices.json (example)
{
  "desk lamp": {
    "ip": "192.168.1.27",
    "room": "office",
    "aliases": ["desk", "task light", "office lamp"]
  },
  "bedroom strip": {
    "ip": "192.168.1.35",
    "room": "bedroom",
    "aliases": ["bedroom", "bed lights"]
  },
  "living room": {
    "ip": "192.168.1.40",
    "room": "living room",
    "aliases": ["living", "couch light"]
  }
}
```

---

## Integration with Margot

### 1. Connect WiZ MCP Server

```python
# app/services/mcp_manager.py

async def connect_wiz_lights(self):
    """Connect to WiZ Lights MCP server"""
    
    process = await asyncio.create_subprocess_exec(
        'python',
        'mcp_servers/wiz_lights/server.py',
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE
    )
    
    server = MCPServer(
        name="wiz_lights",
        process=process,
        transport="stdio"
    )
    
    self.servers["wiz_lights"] = server
    await self._initialize_server(server)
    return server
```

### 2. Example Orchestration Workflows

```python
# app/workflows/home_automation.py

async def evening_routine():
    """Execute evening routine"""
    
    # Turn off bright lights
    await tool_registry.execute_tool(
        "wiz_lights_set_room_state",
        {
            "room": "office",
            "power": "off"
        }
    )
    
    # Set bedroom to warm, dim light
    await tool_registry.execute_tool(
        "wiz_lights_set_light_state",
        {
            "device": "bedroom strip",
            "power": "on",
            "brightness": 20,
            "temperature_kelvin": 2700
        }
    )
    
    return "Evening routine complete"

async def focus_mode():
    """Activate focus mode"""
    
    # Bright, cool light for concentration
    await tool_registry.execute_tool(
        "wiz_lights_set_light_state",
        {
            "device": "desk lamp",
            "power": "on",
            "brightness": 100,
            "temperature_kelvin": 5000  # Cool white
        }
    )
    
    return "Focus mode activated"

async def notification_pulse(device: str = "desk lamp"):
    """Visual notification"""
    
    await tool_registry.execute_tool(
        "wiz_lights_pulse_light",
        {
            "device": device,
            "count": 2,
            "interval": 0.3
        }
    )
```

---

## Example User Interactions

### Basic Control
```
User: "Turn off the desk lamp"

Margot:
├─ Parses intent → set_light_state tool call
├─ WiZ MCP: Sends UDP to 192.168.1.27
└─ Response: "The desk lamp is now off."
```

### Scene Creation
```
User: "Set up my focus mode"

Margot:
├─ set_light_state: desk lamp → 100% brightness, cool white
├─ set_light_state: bedroom → off
├─ Desktop Commander: Close Slack, Twitter
└─ Response: "Focus mode activated. Desk lamp at full brightness, distractions closed."
```

### Room Control
```
User: "Turn off all office lights"

Margot:
├─ set_room_state: office → off
└─ Response: "All office lights are now off (3 devices)."
```

### Notification
```
User: "Remind me in 5 minutes"

Margot (after 5 minutes):
├─ pulse_light: desk lamp → 3 flashes
└─ "5 minute reminder!"
```

---

## Testing Strategy

### Unit Tests
```python
# tests/test_wiz_controller.py

@pytest.mark.asyncio
async def test_set_light_on():
    """Test turning light on"""
    result = await WizController.set_light_state(
        ip="192.168.1.27",
        power="on",
        brightness=50
    )
    
    assert result["success"] == True
    assert result["state"] == "on"
    assert result["brightness"] == 50

@pytest.mark.asyncio
async def test_device_registry():
    """Test device name resolution"""
    registry = DeviceRegistry()
    registry.add_device("test lamp", "192.168.1.99")
    
    ip = registry.get_ip("test lamp")
    assert ip == "192.168.1.99"

@pytest.mark.asyncio
async def test_discover_lights():
    """Test light discovery"""
    devices = await WizController.discover_lights(timeout=2)
    assert len(devices) >= 0  # May be empty if no lights
```

### Integration Tests
```python
@pytest.mark.asyncio
async def test_full_workflow():
    """Test complete control workflow"""
    
    # Connect MCP server
    server = await mcp_manager.connect_wiz_lights()
    
    # Register tools
    await tool_registry.register_mcp_tools("wiz_lights")
    
    # Execute via LLM
    response = await llm_service.complete_with_tools(
        messages=[{
            "role": "user",
            "content": "Turn on the desk lamp at 50% brightness"
        }]
    )
    
    assert response["type"] == "tool_calls"
    assert response["results"][0]["success"] == True
```

---

## Security Considerations

1. **Network Security**
   - WiZ protocol requires local network access
   - No authentication on UDP protocol
   - Ensure Margot only exposes to trusted users
   - Consider network segmentation (IoT VLAN)

2. **Input Validation**
   - Validate all color hex codes
   - Clamp brightness/temperature to valid ranges
   - Sanitize device names (no command injection)

3. **Rate Limiting**
   - Limit commands per minute to prevent spam
   - Prevent rapid on/off cycles (bulb wear)

4. **Privacy**
   - Don't log which lights are on/off (activity tracking)
   - Don't share light patterns with external services

---

## Future Enhancements

### Phase 1: Enhanced Control
- [ ] Scene management (save/restore configurations)
- [ ] Scheduling (turn lights on/off at specific times)
- [ ] Gradual transitions (fade in/out over time)
- [ ] Circadian rhythm mode (auto-adjust color temp)

### Phase 2: Multi-Room
- [ ] Room grouping improvements
- [ ] Zone control (downstairs, upstairs)
- [ ] Activity-based scenes (movie mode, party mode)

### Phase 3: Integration
- [ ] Sync with calendar (meeting in progress → red light)
- [ ] Sync with weather (cloudy day → brighter lights)
- [ ] Sync with music (beat-reactive lighting)
- [ ] HomeKit bridge for Siri control

### Phase 4: Remote Access
- [ ] WiZ Pro API integration (for remote control)
- [ ] Secure tunneling for away-from-home access
- [ ] Push notifications for light state changes

---

## Success Criteria

- [ ] WiZ MCP server connects successfully
- [ ] Can discover lights on local network
- [ ] Can control individual lights (on/off, brightness)
- [ ] Can set color and color temperature
- [ ] Can control rooms (multiple lights)
- [ ] Device registry persists across restarts
- [ ] Tools available via LLM function calling
- [ ] Natural language control works end-to-end
- [ ] Error handling for offline/missing devices
- [ ] Latency < 500ms for commands

---

## Installation Instructions

```bash
# 1. Install Python dependencies
cd margot-backend/mcp_servers/wiz_lights
pip install fastmcp pywizlight --break-system-packages

# 2. Discover your lights
python -c "
import asyncio
from pywizlight import discovery

async def find():
    bulbs = await discovery.discover_lights()
    for b in bulbs:
        print(f'Found: {b.ip} (MAC: {b.mac})')

asyncio.run(find())
"

# 3. Create device registry
cat > wiz_devices.json << EOF
{
  "desk lamp": {
    "ip": "YOUR_LIGHT_IP_HERE",
    "room": "office",
    "aliases": ["desk", "office lamp"]
  }
}
EOF

# 4. Test the server
python server.py
# In another terminal:
# echo '{"jsonrpc":"2.0","method":"tools/list","id":1}' | python server.py

# 5. Connect from Margot
# Add to MCP manager connection code
```

---

## References

- WiZ Local Control Protocol: https://docs.pro.wizconnected.com/
- pywizlight Library: https://github.com/sbidy/pywizlight
- FastMCP Documentation: https://github.com/jlowin/fastmcp
- WiZ Pro API (for remote): https://apidocs.pro.wizconnected.com/

---

## Notes

**When to Implement:**
- ✅ After core dev assistant features (Desktop Commander, GitHub)
- ✅ Week 7-8 as a "fun demo" of physical world integration
- ✅ Before deciding on home automation vs dev tool focus

**Alternative Approaches:**
- Could use Node.js instead of Python (see original document)
- Could use WiZ Pro API for remote control (requires OAuth)
- Could integrate with HomeKit/Home Assistant instead

**Cost:** $0 (local protocol, no cloud subscription needed)

**Latency:** ~50-200ms (UDP on local network)

**Reliability:** High (no internet dependency)
