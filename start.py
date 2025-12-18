import subprocess
import time
import signal
import sys

# Start FastAPI backend with uvicorn
backend_cmd = [
    "python", "-m", "uvicorn",
    "app.api:app", "--host", "127.0.0.1", "--port", "8000", "--reload"
]

# Start Streamlit frontend
frontend_cmd = [
    "streamlit", "run", "app_streamlit.py", "--server.port", "8501"
]

processes = []

try:
    print("🚀 Starting backend (FastAPI)...")
    backend_process = subprocess.Popen(backend_cmd)
    processes.append(backend_process)

    # give backend a second to boot before frontend tries to talk to it
    time.sleep(2)

    print("🚀 Starting frontend (Streamlit)...")
    frontend_process = subprocess.Popen(frontend_cmd)
    processes.append(frontend_process)

    # Wait until one of them exits (Ctrl+C will trigger)
    while True:
        retcodes = [p.poll() for p in processes]
        if any(rc is not None for rc in retcodes):
            break
        time.sleep(1)

except KeyboardInterrupt:
    print("\n🛑 Stopping both services...")
    for p in processes:
        p.send_signal(signal.SIGINT)

finally:
    for p in processes:
        if p.poll() is None:  # still running
            p.terminate()
    sys.exit(0)
