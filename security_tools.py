import platform
import shutil
import subprocess
from datetime import datetime, timezone


SECURITY_TOOLS = {
    "nmap": ["--version"],
    "wireshark": ["--version"],
    "tshark": ["--version"],
    "ssh": ["-V"],
    "clamscan": ["--version"],
    "lynis": ["--version"],
}


def detect_tool(name, version_args):
    executable = shutil.which(name)

    if not executable:
        return {
            "name": name,
            "installed": False,
            "version": "Not installed",
        }

    try:
        result = subprocess.run(
            [executable, *version_args],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )

        output = (result.stdout + result.stderr).strip()
        version = output.splitlines()[0][:200] if output else "Version unavailable"

        return {
            "name": name,
            "installed": True,
            "version": version,
        }

    except subprocess.TimeoutExpired:
        return {
            "name": name,
            "installed": True,
            "version": "Version check timed out",
        }

    except OSError:
        return {
            "name": name,
            "installed": True,
            "version": "Version check failed",
        }


def get_inventory():
    results = [
        detect_tool(name, args)
        for name, args in SECURITY_TOOLS.items()
    ]

    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "system": platform.system(),
        "release": platform.release(),
        "architecture": platform.machine(),
        "tools": results,
    }


def format_inventory():
    inventory = get_inventory()

    lines = [
        "Zolid Local Security Inventory",
        f"Time: {inventory['timestamp']}",
        f"System: {inventory['system']}",
        f"Kernel: {inventory['release']}",
        f"Architecture: {inventory['architecture']}",
        "",
        "Installed security tools:",
    ]

    for tool in inventory["tools"]:
        status = "Installed" if tool["installed"] else "Not installed"
        lines.append(
            f"- {tool['name']}: {status} — {tool['version']}"
        )

    lines.append("")
    lines.append("Read-only inventory. No scans were performed.")

    return "\n".join(lines)


if __name__ == "__main__":
    print(format_inventory())
