"""Extract a 4-bit test vector from the locally supplied SciPy 1.11 face dataset."""
from scipy.misc import face
from pathlib import Path
a=face(gray=True)[440:472,650:666]//16
Path(__file__).with_name("pixels.txt").write_text(''.join(' '.join(map(str,row))+'\n' for row in a))
