import os
import sys
import subprocess
import json

# Ensure UTF-8 output for console
if sys.stdout.encoding != 'utf-8':
    try:
        import io
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')
    except: pass

def nmem_command(args):
    cmd = [sys.executable, "-m", "neural_memory.cli"] + args
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', env=env)
        return result.stdout.strip()
    except Exception as e:
        return f"Error: {e}"

def remember(text, mem_type="fact"):
    return nmem_command(["remember", text, "--type", mem_type])

def recall(query):
    return nmem_command(["recall", query])

def stats():
    return nmem_command(["stats"])

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python zmem.py [remember|recall|stats] [args...]")
        sys.exit(1)
    
    cmd = sys.argv[1]
    if cmd == "remember":
        print(remember(" ".join(sys.argv[2:])))
    elif cmd == "recall":
        print(recall(" ".join(sys.argv[2:])))
    elif cmd == "stats":
        print(stats())
