#!/usr/bin/env python3
"""
benchmark.py
Automates parallel performance testing for the Translation System.
Runs the translation with 1, 2, and 4 slaves and prints a speedup table.
"""

import subprocess
import time
import os
import signal
import sys

# Configuration
BOOK_PATH = "sample_book.txt"
SLAVE_CMD = ["./slave/slave_worker", "--threads", "4"]
CLIENT_CMD = ["python3", "run_client.py", BOOK_PATH]
MASTER_CMD = ["python3", "run_master.py"]
GATEWAY_CMD = ["python3", "master/mock_translate_api.py"]

def kill_all():
    """Kills all related processes."""
    subprocess.run("pkill -9 -f slave_worker", shell=True, stderr=subprocess.DEVNULL)
    subprocess.run("pkill -9 -f run_master.py", shell=True, stderr=subprocess.DEVNULL)
    subprocess.run("pkill -9 -f mock_translate_api.py", shell=True, stderr=subprocess.DEVNULL)
    time.sleep(1)

def run_benchmark(num_slaves):
    print(f"\n>>> Running benchmark with {num_slaves} slave(s)...")
    
    # 1. Start Gateway
    gateway = subprocess.Popen(GATEWAY_CMD, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1)
    
    # 2. Start Master
    master = subprocess.Popen(MASTER_CMD, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1)
    
    # 3. Start Slaves
    slaves = []
    for _ in range(num_slaves):
        s = subprocess.Popen(SLAVE_CMD, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        slaves.append(s)
    
    time.sleep(2) # Give slaves time to register
    
    # 4. Run Client and measure time
    start_time = time.time()
    subprocess.run(CLIENT_CMD, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    end_time = time.time()
    
    duration = end_time - start_time
    
    # 5. Cleanup
    for s in slaves:
        s.kill()
    master.kill()
    gateway.kill()
    kill_all()
    
    return duration

if __name__ == "__main__":
    if not os.path.exists(BOOK_PATH):
        print(f"Error: {BOOK_PATH} not found.")
        sys.exit(1)

    results = {}
    slave_counts = [1, 2, 4]

    print("╔══════════════════════════════════════════════════╗")
    print("║   PARALLEL PERFORMANCE BENCHMARKING              ║")
    print("╚══════════════════════════════════════════════════╝")
    
    kill_all()
    
    for count in slave_counts:
        duration = run_benchmark(count)
        results[count] = duration
        print(f"    Completed in {duration:.2f} seconds")

    # Generate table
    print("\n" + "═" * 50)
    print(f"{'Slaves':<10} | {'Time (s)':<12} | {'Speedup':<10} | {'Efficiency'}")
    print("-" * 50)
    
    base_time = results[1]
    for count in slave_counts:
        t = results[count]
        speedup = base_time / t
        efficiency = (speedup / count) * 100
        print(f"{count:<10} | {t:<12.2f} | {speedup:<10.2f}x | {efficiency:.1f}%")
    print("═" * 50)
