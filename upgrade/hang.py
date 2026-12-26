"""Type the line into a real terminal as an ordinary user, then close the terminal, or press ctrl-c, after 10 s."""
import os, pty, sys, time
pid, fd = pty.fork()
if pid == 0:
    os.execvp("bash", ["bash", "--norc", "-i"])
time.sleep(1)
os.write(fd, open("/tmp/line", "rb").read().strip() + b"\n")
time.sleep(10)
if sys.argv[1] == "ctrl-c":
    os.write(fd, b"\x03")
    time.sleep(2)
os.close(fd)
print("  ", sys.argv[1], "sent")
