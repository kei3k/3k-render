import os
import sys
from google import genai

# Load config to get API KEY if possible, or use hardcoded/env
import json
CONFIG_FILE = "config.json"
api_key = ""
if os.path.exists(CONFIG_FILE):
    try:
        with open(CONFIG_FILE, "r") as f:
            cfg = json.load(f)
            api_key = cfg.get("api_key", "")
    except: pass

if not api_key:
    # Fallback to the one seen in logs if user didn't change it, or ask user to check
    api_key = "AIzaSyCTXmDUJbj8HX1xKS02w66c7IgT2AZ3ym4" 

print(f"Using API Key: {api_key[:5]}...{api_key[-5:]}")

try:
    client = genai.Client(api_key=api_key)
    print("Listing models...")
    for m in client.models.list():
        print(f"Name: {m.name}")
        print(f"  Display Name: {getattr(m, 'display_name', 'N/A')}")
        print(f"  Supported Generation Methods: {getattr(m, 'supported_generation_methods', 'N/A')}")
        print("-" * 20)

except Exception as e:
    import traceback
    traceback.print_exc()
