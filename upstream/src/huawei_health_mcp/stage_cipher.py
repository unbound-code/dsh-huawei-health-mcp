"""Write ciphertext only. This helper never opens the active vault."""
import os
import sys
from pathlib import Path

def stage(path, data):
    try:
        file = path.open('xb')
    except FileExistsError:
        return 3
    with file:
        print('owned', flush=True)
        if file.write(data) != len(data):
            raise OSError('short write')
        file.flush()
        os.fsync(file.fileno())
    return 0 if path.read_bytes() == data else 2

if __name__ == '__main__':
    candidate = Path(sys.argv[1])
    if not candidate.name.startswith('.dsh-stage-') or candidate.suffix != '.tmp':
        sys.exit(2)
    sys.exit(stage(candidate, sys.stdin.buffer.read()))
