import os
import json
import socket
import ipaddress
import logging
import threading
import uuid

logger = logging.getLogger(__name__)

CONFIG_FILE = os.environ.get(
    "WIFI_CONFIG_PATH",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "wifi_config.json"),
)
REDIS_CONFIG_KEY = "manit:wifi-config"
_config_lock = threading.Lock()
_redis_client = None


def _is_production():
    return os.environ.get("APP_ENV", os.environ.get("FLASK_ENV", "development")).lower() == "production"


def _env_bool(name, default=False):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


def _redis_enabled():
    return _env_bool("WIFI_CONFIG_REDIS", _is_production())


def _get_redis_client():
    global _redis_client
    if _redis_client is not None:
        return _redis_client or None
    if not _redis_enabled() or not os.environ.get("REDIS_URL"):
        _redis_client = False
        return None
    try:
        import redis
        _redis_client = redis.from_url(os.environ["REDIS_URL"], decode_responses=True)
        _redis_client.ping()
        return _redis_client
    except Exception as exc:
        logger.error("Shared Wi-Fi configuration is unavailable: %s", exc)
        _redis_client = False
        return None


def get_default_config():
    return {
        "wifi_ssid": "MANIT",
        "wifi_password": "",
        # Production fails closed until an explicit network is configured.
        "allowed_ip_or_subnet": "" if _is_production() else "202.89.0.0/16",
        "enforce_wifi_restriction": True,
        "use_dhcp": True,
        "gateway": "202.89.79.1",
        "dns": ["10.3.1.1", "10.3.1.2"],
    }


def load_wifi_config():
    """Load file, optional shared Redis, and environment configuration in that order."""
    config = get_default_config()
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as config_file:
                data = json.load(config_file)
            if not isinstance(data, dict):
                raise ValueError("Wi-Fi configuration must be a JSON object")
            config.update(data)
        except Exception as exc:
            logger.error("Failed to load Wi-Fi configuration: %s", exc)
            if _is_production():
                config["allowed_ip_or_subnet"] = ""

    if _redis_enabled():
        client = _get_redis_client()
        if client:
            try:
                shared = client.get(REDIS_CONFIG_KEY)
                if shared:
                    shared_config = json.loads(shared)
                    if isinstance(shared_config, dict):
                        config.update(shared_config)
            except Exception as exc:
                logger.error("Failed to read shared Wi-Fi configuration: %s", exc)
                if _is_production():
                    config["allowed_ip_or_subnet"] = ""

    for env_name, config_name in (
        ("WIFI_SSID", "wifi_ssid"),
        ("WIFI_PASSWORD", "wifi_password"),
        ("ALLOWED_IP_OR_SUBNET", "allowed_ip_or_subnet"),
    ):
        if env_name in os.environ:
            config[config_name] = os.environ[env_name]
    if "ENFORCE_WIFI_RESTRICTION" in os.environ:
        config["enforce_wifi_restriction"] = _env_bool("ENFORCE_WIFI_RESTRICTION", True)
    return config


def save_wifi_config(config):
    """Atomically save Wi-Fi settings locally and to shared Redis when configured."""
    if _redis_enabled():
        client = _get_redis_client()
        if not client:
            return False
        try:
            client.set(REDIS_CONFIG_KEY, json.dumps(config))
        except Exception as exc:
            logger.error("Failed to save shared Wi-Fi configuration: %s", exc)
            return False

    try:
        with _config_lock:
            directory = os.path.dirname(os.path.abspath(CONFIG_FILE))
            os.makedirs(directory, exist_ok=True)
            temp_path = f"{CONFIG_FILE}.{uuid.uuid4().hex}.tmp"
            try:
                with open(temp_path, "w", encoding="utf-8") as config_file:
                    json.dump(config, config_file, indent=2)
                    config_file.flush()
                    os.fsync(config_file.fileno())
                os.replace(temp_path, CONFIG_FILE)
            finally:
                if os.path.exists(temp_path):
                    os.remove(temp_path)
        return True
    except Exception as exc:
        logger.error("Failed to save Wi-Fi configuration: %s", exc)
        return False

def normalize_allowed_network(value):
    """Normalize an IP, CIDR subnet, or inclusive start-end IP range."""
    if not isinstance(value, str):
        raise ValueError("Enter a valid IP address, CIDR subnet, or IP range.")

    value = value.strip()
    if not value:
        return ""

    try:
        while "--" in value:
            value = value.replace("--", "-")

        if "-" in value:
            parts = [part.strip() for part in value.split("-") if part.strip()]
            if len(parts) != 2:
                raise ValueError
            start = ipaddress.ip_address(parts[0])
            end = ipaddress.ip_address(parts[1])
            if start.version != end.version or start > end:
                raise ValueError
            return f"{start}-{end}"
        if "/" in value:
            network = ipaddress.ip_network(value, strict=False)
        else:
            address = ipaddress.ip_address(value)
            prefix = 32 if address.version == 4 else 128
            network = ipaddress.ip_network(f"{address}/{prefix}", strict=False)
    except ValueError as e:
        raise ValueError("Enter a valid IP address, CIDR subnet, or ordered IP range.") from e

    return str(network)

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
    """Return the configured allowlist, or the host LAN subnet when none is configured."""
    config = load_wifi_config()
    allowed = config.get("allowed_ip_or_subnet") or ""
    if not isinstance(allowed, str):
        return None
    allowed = allowed.strip()
    if allowed:
        if "-" in allowed:
            return None
        try:
            return ipaddress.ip_network(normalize_allowed_network(allowed), strict=False)
        except ValueError:
            return None

    # Development-only fallback. Production requires an explicit allowlist.
    if _is_production():
        return None
    local_ip = get_local_ip()
    if local_ip and local_ip != "202.89.79.43":
        octets = local_ip.split(".")
        if len(octets) == 4:
            return ipaddress.ip_network(f"{octets[0]}.{octets[1]}.{octets[2]}.0/24", strict=False)
    return None


def is_client_allowed(remote_addr):
    """Validate whether client's IP is allowed by Wi-Fi rules."""
    config = load_wifi_config()
    logger.debug("Checking client IP against classroom network")

    if not config.get("enforce_wifi_restriction", True):
        return True, "Wi-Fi restriction disabled"

    if not remote_addr:
        return False, "No client IP detected"

    try:
        client_ip = ipaddress.ip_address(remote_addr)
    except ValueError:
        return False, f"Invalid client IP: {remote_addr}"

    if client_ip.is_loopback:
        if _env_bool("ALLOW_LOCALHOST_WIFI", not _is_production()):
            return True, "Localhost allowed for development"
        return False, "Loopback access is disabled in production"

    allowed = config.get("allowed_ip_or_subnet") or ""
    if not isinstance(allowed, str):
        return False, "Invalid allowed IP address or subnet configuration"
    allowed = allowed.strip()
    if allowed:
        if "-" in allowed:
            try:
                normalized_range = normalize_allowed_network(allowed)
                start_text, end_text = normalized_range.split("-", 1)
                start = ipaddress.ip_address(start_text)
                end = ipaddress.ip_address(end_text)
            except ValueError:
                return False, f"Invalid allowed IP range: {allowed}"
            if client_ip.version != start.version:
                return False, f"Client IP {client_ip} is outside the allowed IP range {normalized_range}"
            if start <= client_ip <= end:
                return True, f"Client IP {client_ip} in allowed IP range {normalized_range}"
            return False, f"Client IP {client_ip} outside allowed IP range {normalized_range}"
        try:
            net = ipaddress.ip_network(normalize_allowed_network(allowed), strict=False)
        except ValueError:
            return False, f"Invalid allowed IP address or subnet: {allowed}"
    else:
        net = get_effective_network()
    logger.debug("Effective classroom network: %s", net)

    if net:
        if client_ip in net:
            return True, f"Client IP {client_ip} in allowed network {net}"
        return False, f"Client IP {client_ip} not in Wi-Fi network {net}"

    return False, f"Client IP {client_ip} is not in an allowed network"

def get_network_summary():
    """Return summary dictionary for UI and startup banner."""
    config = load_wifi_config()
    local_ip = get_local_ip()
    net = get_effective_network()
    configured_network = config.get("allowed_ip_or_subnet")
    if not isinstance(configured_network, str):
        configured_network = ""

    return {
        "wifi_ssid": config.get("wifi_ssid", "MANIT"),
        "wifi_password": config.get("wifi_password", ""),
        "configured_network": configured_network,
        "effective_subnet": configured_network or (str(net) if net else "No valid network configured"),
        "server_ip": local_ip,
        "enforce_wifi_restriction": config.get("enforce_wifi_restriction", True),
        "gateway": config.get("gateway", ""),
        "dns": config.get("dns", [])
    }