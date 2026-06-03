import threading
import subprocess

def run_dukeup():
    subprocess.run(['python', 'dukeup.py'])
    print("dukeup.py finished!")

def run_taylor():
    subprocess.run(['python', 'taylor.py'])
    print("taylor.py finished!")

# Create threads for both scripts
t1 = threading.Thread(target=run_dukeup)
t2 = threading.Thread(target=run_taylor)

# Start both at the same time
t1.start()
t2.start()

# Wait for both to finish
t1.join()
t2.join()

print("Both scripts completed!")