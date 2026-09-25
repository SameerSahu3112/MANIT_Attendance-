import os
import json
import socket
import ipaddress

CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wifi_config.json")

def get_default_config():
    return {
        "wifi_ssid": "MANIT",
        "wifi_password": "",
        "allowed_ip_or_subnet": "10.132.0.0/16",
        "enforce_wifi_restriction": True,
        "allow_localhost": True
    }

def load_wifi_config():
    """Load configuration from wifi_config.json or create default if not exists."""
    if not os.path.exists(CONFIG_FILE):
        config = get_default_config()
        save_wifi_config(config)
        return config
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            config = get_default_config()
            config.update(data)
            return config
    except Exception as e:
        print(f"[WIFI CONFIG ERROR] Failed to load {CONFIG_FILE}: {e}")
        return get_default_config()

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

def is_client_allowed(remote_addr):
    """Validate whether client's IP is allowed by Wi-Fi rules."""
    config = load_wifi_config()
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

    net = get_effective_network()
    if net:
        if client_ip in net:
            return True, f"Client IP {client_ip} in allowed network {net}"
        return False, f"Client IP {client_ip} not in Wi-Fi network {net}"

    # If no network derived, allow private LAN addresses
    if client_ip.is_private:
        return True, f"Client IP {client_ip} in private LAN"

    return False, f"Client IP {client_ip} is not on classroom Wi-Fi"

def get_network_summary():
    """Return summary dictionary for UI and startup banner."""
    config = load_wifi_config()
    local_ip = get_local_ip()
    net = get_effective_network()
    return {
        "wifi_ssid": config.get("wifi_ssid", "MANIT"),
        "wifi_password": config.get("wifi_password", ""),
        "configured_network": config.get("10.132.0.0/16") or (str(net) if net else "Auto LAN"),
        "effective_subnet": str(net) if net else "10.132.0.0/16",
        "server_ip": local_ip,
        "enforce_wifi_restriction": config.get("enforce_wifi_restriction", True),
        "allow_localhost": config.get("allow_localhost", True)
    }

