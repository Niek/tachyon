#!/usr/bin/env python3
"""Start a server and time how long it takes until it answers: start.py --url <a URL it must answer> -- <command...>

Prints one line of JSON with the process id and the seconds to the first answer, and leaves the server running.
"""
import json, subprocess, sys, time, urllib.request

i = sys.argv.index("--")
url = sys.argv[sys.argv.index("--url") + 1]
t = time.perf_counter()
p = subprocess.Popen(sys.argv[i + 1:], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
while True:
    try:
        if urllib.request.urlopen(url, timeout=2).status == 200:
            break
    except OSError:
        pass
    if p.poll() is not None:
        sys.exit(f"the server stopped with {p.returncode}")
    if time.perf_counter() - t > 300:
        sys.exit("no answer within 300 s")
    time.sleep(0.005)
print(json.dumps({"pid": p.pid, "seconds_to_first_answer": round(time.perf_counter() - t, 3)}))
