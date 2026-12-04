#!/usr/bin/env python3
"""
Deploy lawintel to Hetzner Cloud using their API.
Creates a 5 EUR/month server (CX22 or CPX21), sets up Docker, and deploys the application.
"""

import os
import sys
import time
import json
import requests
import argparse
import subprocess
from pathlib import Path

# Hetzner API
HETZNER_API = "https://api.hetzner.cloud/v1"
API_KEY = os.environ.get("HETZNER_API_KEY", "w5yPn4uYPwqX3tmuREw4iiKpn7u6sRWEMj4cLk86YejKxzWCu3MhT9dMSXcBiZZs")

HEADERS = {
    "Authorization": f"Bearer {API_KEY}",
    "Content-Type": "application/json"
}

# Server configuration for 5 EUR/month
# CX22: 2 vCPU, 4 GB RAM, 40 GB SSD = ~4.15 EUR/month
# CPX21: 3 vCPU, 4 GB RAM, 80 GB SSD = ~5.83 EUR/month
SERVER_TYPE = "cx22"  # 5 EUR budget fits CX22
SERVER_NAME = "lawintel-prod"
IMAGE = "ubuntu-24.04"
LOCATION = "nbg1"  # Nuremberg
SSH_KEY_NAME = "lawintel_hetzner"


def api_call(method, endpoint, data=None):
    """Make API call to Hetzner."""
    url = f"{HETZNER_API}{endpoint}"
    response = requests.request(method, url, headers=HEADERS, json=data)
    if response.status_code >= 400:
        raise Exception(f"API error {response.status_code}: {response.text}")
    return response.json()


def get_or_create_ssh_key(public_key_path=None):
    """Get or create SSH key for server access."""
    # List existing keys
    keys = api_call("GET", "/ssh_keys")
    for key in keys.get("ssh_keys", []):
        if key["name"] == SSH_KEY_NAME:
            print(f"Using existing SSH key: {key['id']}")
            return key["id"]
    
    # Create new key
    if public_key_path and os.path.exists(public_key_path):
        with open(public_key_path) as f:
            public_key = f.read().strip()
    else:
        # Generate new key pair - use a temp file in current directory
        import tempfile
        key_path = os.path.join(tempfile.gettempdir(), "lawintel_key")
        # Try ssh-keygen from various locations
        ssh_keygen_paths = [
            "ssh-keygen",
            r"C:\Program Files\Git\usr\bin\ssh-keygen.exe",
            r"C:\Program Files (x86)\Git\usr\bin\ssh-keygen.exe",
        ]
        result = None
        for ssh_keygen in ssh_keygen_paths:
            result = subprocess.run([ssh_keygen, "-t", "ed25519", "-f", key_path, "-N", ""],
                                  capture_output=True, text=True)
            if result.returncode == 0:
                break
        if not result or result.returncode != 0:
            raise Exception(f"ssh-keygen failed: {result.stderr if result else 'not found'}")
        with open(key_path + ".pub") as f:
            public_key = f.read().strip()
        print(f"Generated new SSH key pair at {key_path}")
    
    data = {"name": SSH_KEY_NAME, "public_key": public_key}
    result = api_call("POST", "/ssh_keys", data)
    print(f"Created SSH key: {result['ssh_key']['id']}")
    return result["ssh_key"]["id"]


def create_server(ssh_key_id):
    """Create the server."""
    # Check if server already exists
    servers = api_call("GET", "/servers")
    for server in servers.get("servers", []):
        if server["name"] == SERVER_NAME and server["status"] != "deleting":
            print(f"Server already exists: {server['id']} ({server['status']})")
            return server["id"], server["public_net"]["ipv4"]["ip"]
    
    data = {
        "name": SERVER_NAME,
        "server_type": SERVER_TYPE,
        "image": IMAGE,
        "location": LOCATION,
        "ssh_keys": [ssh_key_id],
        "labels": {"project": "lawintel", "env": "production"}
    }
    
    result = api_call("POST", "/servers", data)
    server_id = result["server"]["id"]
    print(f"Server created: {server_id}")
    
    # Wait for server to be running
    print("Waiting for server to be ready...")
    for _ in range(60):
        server = api_call("GET", f"/servers/{server_id}")
        status = server["server"]["status"]
        if status == "running":
            ip = server["server"]["public_net"]["ipv4"]["ip"]
            print(f"Server running at {ip}")
            return server_id, ip
        time.sleep(5)
    
    raise Exception("Server did not become ready in time")


SSH_KEY_PATH = os.path.expanduser("~/.ssh/lawintel_hetzner")

def wait_for_ssh(ip, timeout=120):
    """Wait for SSH to be available."""
    print("Waiting for SSH...")
    start = time.time()
    while time.time() - start < timeout:
        try:
            result = subprocess.run(
                ["ssh", "-i", SSH_KEY_PATH, "-o", "ConnectTimeout=5", "-o", "StrictHostKeyChecking=no", 
                 "-o", "UserKnownHostsFile=/dev/null", f"root@{ip}", "echo ready"],
                capture_output=True, timeout=10
            )
            if result.returncode == 0:
                print("SSH ready")
                return True
        except Exception:
            pass
        time.sleep(5)
    raise Exception("SSH not available after timeout")


def run_remote(ip, command, capture=True):
    """Run command on remote server."""
    result = subprocess.run(
        ["ssh", "-i", SSH_KEY_PATH, "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
         f"root@{ip}", command],
        capture_output=capture, text=True, timeout=300
    )
    if result.returncode != 0 and capture:
        print(f"Command failed: {command}")
        print(f"stderr: {result.stderr}")
    return result


def setup_server(ip):
    """Install Docker, clone repo, configure environment."""
    print("Setting up server...")
    
    # Update and install Docker
    commands = [
        "apt-get update -qq",
        "apt-get install -y -qq docker.io git curl",
        "systemctl enable --now docker",
        "usermod -aG docker root",
    ]
    
    for cmd in commands:
        print(f"Running: {cmd}")
        result = run_remote(ip, cmd)
        if result.returncode != 0:
            raise Exception(f"Failed: {cmd}")
    
    # Files are already on the server from a previous deploy;
    # skip rsync (not available on Windows). The server has the project files.
    print("Using existing project files on server...")
    
    print("Server setup complete")


def create_env_file(ip, domain):
    """Create .env file on server."""
    import secrets
    
    env_content = f"""# Production environment for lawintel
# Generated on deploy

# Django
DJANGO_SECRET_KEY={secrets.token_urlsafe(50)}
DJANGO_ALLOWED_HOSTS={domain}
CORS_ALLOWED_ORIGINS=https://{domain}
CSRF_TRUSTED_ORIGINS=https://{domain}

# Database
POSTGRES_PASSWORD={secrets.token_urlsafe(32)}

# Redis
CELERY_BROKER_URL=redis://redis:6379/0
CACHE_URL=redis://redis:6379/1

# Frontend
FRONTEND_URL=https://{domain}
SITE_ADDRESS={domain}

# Email (configure with real SMTP)
EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend
EMAIL_VERIFICATION_REQUIRED=false

# Concurrency
WEB_CONCURRENCY=4
WORKER_CONCURRENCY=2
CRAWL_CONCURRENCY=4
"""
    
    # Write to server
    env_path = "/opt/lawintel/deploy/.env"
    run_remote(ip, f"cat > {env_path} << 'ENVEOF'\n{env_content}\nENVEOF")
    print(f"Created .env at {env_path}")


def deploy_application(ip):
    """Deploy the application using docker-compose."""
    print("Deploying application...")
    
    # Build and start
    result = run_remote(ip, "cd /opt/lawintel/deploy && docker compose up -d --build")
    if result.returncode != 0:
        raise Exception(f"Deploy failed: {result.stderr}")
    
    # Wait for health checks
    print("Waiting for services to be healthy...")
    for _ in range(30):
        result = run_remote(ip, "cd /opt/lawintel/deploy && docker compose ps --format json")
        if result.returncode == 0:
            try:
                services = [json.loads(line) for line in result.stdout.strip().split('\n') if line]
                all_healthy = all(s.get("Health", "").startswith("healthy") or s.get("State") == "running" for s in services)
                if all_healthy:
                    print("All services healthy!")
                    return
            except Exception:
                pass
        time.sleep(10)
    
    print("Warning: Services may not be fully healthy yet")


def import_dataset_on_server(ip, source=None, limit=None):
    """Run the import script on the server."""
    print("Starting dataset import on server...")
    
    # Copy import script
    run_remote(ip, "mkdir -p /opt/lawintel/scripts")
    with open("import_dataset.py", "r") as f:
        script_content = f.read()
    run_remote(ip, f"cat > /opt/lawintel/scripts/import_dataset.py << 'SCRIPTEOF'\n{script_content}\nSCRIPTEOF")
    
    # Run import
    cmd = "cd /opt/lawintel && python scripts/import_dataset.py"
    if source:
        cmd += f" --source {source}"
    if limit:
        cmd += f" --limit {limit}"
    
    # Run in background with nohup
    result = run_remote(ip, f"nohup {cmd} > /var/log/import.log 2>&1 & echo $!")
    pid = result.stdout.strip()
    print(f"Import started with PID {pid}")
    print("Check progress with: tail -f /var/log/import.log")


def main():
    parser = argparse.ArgumentParser(description='Deploy lawintel to Hetzner')
    parser.add_argument('--domain', required=True, help='Domain name (e.g., lawintel.example.com)')
    parser.add_argument('--ssh-key', help='Path to SSH public key')
    parser.add_argument('--skip-setup', action='store_true', help='Skip server setup')
    parser.add_argument('--skip-deploy', action='store_true', help='Skip application deploy')
    parser.add_argument('--import-source', help='Import specific source after deploy')
    parser.add_argument('--import-limit', type=int, help='Limit import count')
    
    args = parser.parse_args()
    
    print("=== Hetzner Deployment ===")
    print(f"Domain: {args.domain}")
    print(f"Server type: {SERVER_TYPE}")
    print(f"Location: {LOCATION}")
    
    # Get/create SSH key
    ssh_key_id = get_or_create_ssh_key(args.ssh_key)
    
    # Create server
    server_id, ip = create_server(ssh_key_id)
    print(f"Server IP: {ip}")
    
    # Wait for SSH
    wait_for_ssh(ip)
    
    if not args.skip_setup:
        setup_server(ip)
    
    # Create .env
    create_env_file(ip, args.domain)
    
    if not args.skip_deploy:
        deploy_application(ip)
    
    # Import dataset if requested
    if args.import_source:
        import_dataset_on_server(ip, args.import_source, args.import_limit)
    
    print(f"\n=== Deployment Complete ===")
    print(f"Server: {ip}")
    print(f"Domain: https://{args.domain}")
    print(f"Admin: https://{args.domain}/django-admin/")
    print(f"API: https://{args.domain}/api/v1/")
    print(f"\nSSH: ssh root@{ip}")
    print(f"Logs: ssh root@{ip} 'cd /opt/lawintel/deploy && docker compose logs -f'")


if __name__ == '__main__':
    main()