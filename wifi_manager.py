import os
import json
import socket
import ipaddress

CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wifi_config.json")

def get_default_config():
    return {
        "wifi_ssid": "MANIT",
        "wifi_password": "",
        "allowed_ip_or_subnet": "202.89.0.0/16",
        "enforce_wifi_restriction": True,  # FORCE RESTRICTION ON BY DEFAULT
        "allow_localhost": False,  # DISABLE LOCALHOST BY DEFAULT TO TEST
        "use_dhcp": True,
        "ip_range": {
            "start": "202.89.79.1",
            "end": "202.89.79.254",
            "subnet_mask": "255.255.0.0"
        },
        "gateway": "202.89.79.1",
        "dns": [
            "10.3.1.1",
            "10.3.1.2"
        ]
    }

def load_wifi_config():
    """Load configuration from wifi_config.json or create default if not exists."""
    config = get_default_config()
    
    # Load from JSON file if exists
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                config.update(data)
                print(f"[DEBUG] Loaded wifi config from file: enforce_wifi_restriction={config.get('enforce_wifi_restriction')}, allowed_ip_or_subnet={config.get('allowed_ip_or_subnet')}")
        except Exception as e:
            print(f"[WIFI CONFIG ERROR] Failed to load {CONFIG_FILE}: {e}")
    else:
        print(f"[DEBUG] Config file not found, using defaults")
    
    # Override with environment variables if set (for Render/deployment)
    if os.getenv("WIFI_ENFORCE_RESTRICTION"):
        config["enforce_wifi_restriction"] = os.getenv("WIFI_ENFORCE_RESTRICTION").lower() in ["true", "1", "yes"]
    if os.getenv("WIFI_IP_RANGE_START"):
        if "ip_range" not in config:
            config["ip_range"] = {}
        config["ip_range"]["start"] = os.getenv("WIFI_IP_RANGE_START")
    if os.getenv("WIFI_IP_RANGE_END"):
        if "ip_range" not in config:
            config["ip_range"] = {}
        config["ip_range"]["end"] = os.getenv("WIFI_IP_RANGE_END")
    
    print(f"[DEBUG] Final config: enforce_wifi_restriction={config.get('enforce_wifi_restriction')}, ip_range={config.get('ip_range')}")
    return config

def save_wifi_config(config):
    """Save Wi-Fi settings to wifi_config.json."""
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=2)
        return True
    except Exception as e:
        print(f"[WIFI CONFIG ERROR] Failed to save {CONFIG_FILE}: {e}")
        return False

def get_local_ip():
    """Detect the local machine's primary LAN / Wi-Fi IP address."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # Does not actually transmit packets, just routes to determine local outbound interface
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
    except Exception:
        ip = "127.0.0.1"
    finally:
        s.close()
    return ip

def set_allowed_network_from_ip(client_ip, prefix_len=24):
    """
    Auto-detect the classroom's current network from a live request and
    persist it as the allowed range - meant to be called with the
    professor's IP at the moment they start a session, since they're
    physically in the room. This removes the need to hand-configure
    allowed_ip_or_subnet whenever the campus network's public IP changes.

    Skips private/loopback/reserved IPs (e.g. testing from a home network
    or localhost) so a stray non-classroom session doesn't lock everyone
    else out. Returns (updated: bool, network_str_or_reason: str).
    """
    if not client_ip:
        return False, "No client IP provided"

    try:
        ip_obj = ipaddress.ip_address(client_ip)
    except ValueError:
        return False, f"Invalid IP: {client_ip}"

    if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_reserved or ip_obj.is_link_local:
        return False, f"IP {client_ip} is private/local - not updating (likely testing off-campus)"

    try:
        network = ipaddress.ip_network(f"{client_ip}/{prefix_len}", strict=False)
    except ValueError as e:
        return False, f"Could not derive network: {e}"

    config = load_wifi_config()
    config["allowed_ip_or_subnet"] = str(network)
    config["enforce_wifi_restriction"] = True
    save_wifi_config(config)
    return True, str(network)


def get_effective_network():
    """Returns the effective ipaddress.IPv4Network for the Wi-Fi network."""
    config = load_wifi_config()
    allowed = config.get("allowed_ip_or_subnet", "").strip()
    if allowed:
        try:
            if "/" in allowed:
                return ipaddress.ip_network(allowed, strict=False)
            else:
                # If a single IP was given like 192.168.1.45, treat as /24 subnet for the Wi-Fi LAN
                ip_obj = ipaddress.ip_address(allowed)
                if ip_obj.version == 4:
                    octets = allowed.split(".")
                    if len(octets) == 4:
                        return ipaddress.ip_network(f"{octets[0]}.{octets[1]}.{octets[2]}.0/24", strict=False)
                return ipaddress.ip_network(f"{allowed}/32", strict=False)
        except ValueError:
            pass

    # Fallback to local machine's IP subnet
    local_ip = get_local_ip()
    if local_ip and local_ip != "127.0.0.1":
        octets = local_ip.split(".")
        if len(octets) == 4:
            return ipaddress.ip_network(f"{octets[0]}.{octets[1]}.{octets[2]}.0/24", strict=False)
    return None

def is_ip_in_range(ip_str, start_ip, end_ip):
    """Check if an IP address is within the specified range."""
    try:
        ip = ipaddress.ip_address(ip_str)
        start = ipaddress.ip_address(start_ip)
        end = ipaddress.ip_address(end_ip)
        result = start <= ip <= end
        print(f"[RANGE CHECK] IP {ip_str} ({int(ip)}) in range {start_ip} ({int(start)}) - {end_ip} ({int(end)}): {result}")
        return result
    except ValueError as e:
        print(f"[RANGE CHECK ERROR] {e}")
        return False

def is_client_allowed(remote_addr):
    """Validate whether client's IP is allowed by Wi-Fi rules."""
    config = load_wifi_config()
    print(f"[WIFI CHECK] Remote IP: {remote_addr}")
    print(f"[WIFI CHECK] Enforce restriction: {config.get('enforce_wifi_restriction', True)}")
    
    if not config.get("enforce_wifi_restriction", True):
        return True, "Wi-Fi restriction disabled"

    if not remote_addr:
        return False, "No client IP detected"

    try:
        client_ip = ipaddress.ip_address(remote_addr)
    except ValueError:
        return False, f"Invalid client IP: {remote_addr}"

    # Always allow loopback for host teacher machine if configured
    if config.get("allow_localhost", True) and client_ip.is_loopback:
        return True, "Localhost allowed"

    # Check if specific IP range is configured
    ip_range = config.get("ip_range", {})
    print(f"[WIFI CHECK] IP range config: {ip_range}")
    
    if ip_range and "start" in ip_range and "end" in ip_range:
        print(f"[WIFI CHECK] Checking IP range: {ip_range['start']} to {ip_range['end']}")
        if is_ip_in_range(remote_addr, ip_range["start"], ip_range["end"]):
            return True, f"Client IP {remote_addr} in allowed range {ip_range['start']}-{ip_range['end']}"
        else:
            return False, f"Client IP {remote_addr} not in allowed range {ip_range['start']}-{ip_range['end']}"

    # Fallback to subnet check if no IP range is configured
    net = get_effective_network()
    print(f"[WIFI CHECK] Effective network: {net}")
    
    if net:
        if client_ip in net:
            return True, f"Client IP {client_ip} in allowed network {net}"
        return False, f"Client IP {client_ip} not in Wi-Fi network {net}"

    # No specific range or network configured - block everything except localhost
    return False, f"Client IP {client_ip} is not in allowed range"

def get_network_summary():
    """Return summary dictionary for UI and startup banner."""
    config = load_wifi_config()
    local_ip = get_local_ip()
    net = get_effective_network()
    ip_range = config.get("ip_range", {})
    
    # Determine what to show as the effective subnet/range
    if ip_range and "start" in ip_range and "end" in ip_range:
        effective_range = f"{ip_range['start']}-{ip_range['end']}"
    else:
        effective_range = str(net) if net else "10.132.0.0/16"
    
    return {
        "wifi_ssid": config.get("wifi_ssid", "MANIT"),
        "wifi_password": config.get("wifi_password", ""),
        "configured_network": config.get("allowed_ip_or_subnet") or (str(net) if net else "Auto LAN"),
        "effective_subnet": effective_range,
        "server_ip": local_ip,
        "enforce_wifi_restriction": config.get("enforce_wifi_restriction", True),
        "allow_localhost": config.get("allow_localhost", True),
        "ip_range": ip_range,
        "gateway": config.get("gateway", ""),
        "dns": config.get("dns", [])
    }