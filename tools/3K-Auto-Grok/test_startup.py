"""Minimal test: just try get_driver and catch the EXACT error"""
import sys, os, traceback
sys.stdout.reconfigure(line_buffering=True)
sys.stderr.reconfigure(line_buffering=True)

from browser_setup import get_driver, _detect_chrome_version, _clean_profile_locks

profile_path = os.path.join(os.path.dirname(__file__), "Profiles", "1")
_clean_profile_locks(profile_path)

print(">>> Attempting get_driver...", flush=True)
try:
    driver = get_driver(profile_path)
    print(f">>> SUCCESS! Driver type: {type(driver)}", flush=True)
    print(f">>> Current URL: {driver.current_url}", flush=True)
    driver.quit()
except Exception as e:
    print(f">>> FAILED with error:", flush=True) 
    print(f">>> Error type: {type(e).__name__}", flush=True)
    print(f">>> Error message: {e}", flush=True)
    print(">>> Full traceback:", flush=True)
    traceback.print_exc()
    print(">>> END TRACEBACK", flush=True)

print(">>> SCRIPT DONE", flush=True)
