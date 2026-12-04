#!/usr/bin/env python3
"""Create Hetzner server and save info."""
import os
import requests
import time
import subprocess
import json

API_KEY = "w5yPn4uYPwqX3tmuREw4iiKpn7u6sRWEMj4cLk86YejKxzWCu3MhT9dMSXcBiZZs"
HETZNER_API = "https://api.hetzner.cloud/v1"

headers = {
    "Authorization": f"Bearer {API_KEY}",
    "Content-Type": "application/json"
}

SSH_KEY_ID = 133421741

# Server config - cx23: 2 vCPU, 4GB, 40GB = 5.49 EUR/month in nbg1
SERVER_TYPE = "cx23"
SERVER_NAME = "lawintel-prod"
IMAGE = "ubuntu-24.04"
LOCATION = "nbg1"

def api_call(method, endpoint, data=None):
    url = f"{HETZNER_API}{endpoint}"
    response = requests.request(method, url, headers=headers, json=data, timeout=30)
    return response.json(), response.status_code

print("=== Creating Hetzner Server (cx23, 5.49 EUR/month) ===")

# Check if server already exists
data, _ = api_call("GET", "/servers")
for server in data.get("servers", []):
    if server["name"] == SERVER_NAME and server["status"] != "deleting":
        print(f"Server already exists: {server['id']} ({server['status']})")
        ip = server["public_net"]["ipv4"]["ip"]
        print(f"IP: {ip}")
        save_info(server["id"], ip, server.get("root_password"))
        exit(0)

# Create server
print(f"Creating {SERVER_TYPE} server in {LOCATION}...")
data = {
    "name": SERVER_NAME,
    "server_type": SERVER_TYPE,
    "image": IMAGE,
    "location": LOCATION,
    "ssh_keys": [SSH_KEY_ID],
    "labels": {"project": "lawintel", "env": "production"}
}

result, status = api_call("POST", "/servers", data)
if status >= 400:
    print(f"Error creating server: {result}")
    exit(1)

server_id = result["server"]["id"]
root_password = result.get("root_password")
print(f"Server created: {server_id}")
print(f"Root password: {root_password}")

# Wait for server to be running
print("Waiting for server to be ready...")
for i in range(60):
    data, _ = api_call("GET", f"/servers/{server_id}")
    status = data["server"]["status"]
    if status == "running":
        ip = data["server"]["public_net"]["ipv4"]["ip"]
        print(f"Server running at {ip}")
        break
    print(f"  Status: {status}... ({i+1}/60)")
    time.sleep(5)
else:
    print("Timeout waiting for server")
    exit(1)

# Wait for SSH
print("Waiting for SSH...")
for i in range(30):
    try:
        result = subprocess.run([
            "ssh", "-o", "ConnectTimeout=5", "-o", "StrictHostKeyChecking=no",
            "-o", "UserKnownHostsFile=/dev/null", f"root@{ip}", "echo ready"
        ], capture_output=True, timeout=10)
        if result.returncode == 0:
            print("SSH ready")
            break
    except Exception:
        pass
    time.sleep(5)
else:
    print("SSH not ready")
    exit(1)

print(f"\n=== Server Ready ===")
print(f"IP: {ip}")
print(f"SSH: ssh root@{ip}")
if root_password:
    print(f"Password: {root_password}")

save_info(server_id, ip, root_password)

def save_info(server_id, ip, password):
    info = {"ip": ip, "id": server_id, "password": password}
    with open("server_info.json", "w") as f:
        json.dump(info, f, indent=2)
    print(f"\nSaved server info to server_info.json")
    print(f"\nNext steps:")
    print(f"1. SSH to server: ssh root@{ip}")
    print("2. Run setup commands on server")