"""`py vf.py <command>` in the console (~) while playing: the testing tools' commands (#168, D168.1; testing only,
never in the game). `py vf.py help` lists them: go <E N | grid ref>, view <x,y,z,pitch,yaw>, back, list, copy,
overlay on|off, where. See vuckfield_ue/devtools.py."""
import sys

from vuckfield_ue import devtools

devtools.command(sys.argv[1:])
