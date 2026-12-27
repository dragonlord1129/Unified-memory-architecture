"""Execute FIR_Comparison.ipynb once using the board's Python 3 Jupyter kernel."""
from pathlib import Path
import nbformat
from nbclient import NotebookClient

path = Path('FIR_Comparison.ipynb')
notebook = nbformat.read(path, as_version=4)
try:
    NotebookClient(notebook, timeout=180, kernel_name='python3').execute()
finally:
    for cell in notebook.cells:
        for output in cell.get('outputs', []):
            if output.output_type == 'stream':
                print(output.text)
    nbformat.write(notebook, path)
