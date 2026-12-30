Public manuscript draft for IEEE Embedded Systems Letters
Upload the ZIP using New Project > Upload Project in Overleaf. Use main.tex and pdfLaTeX. Compile twice locally for cross-references. The IEEEtran class and vector figures are included. No Python or shell escape is needed for LaTeX.

Confirm the provisional byline, order and affiliation in authors.tex with all contributors. These come from the existing project report. Before submitting, check the current journal template and disclosure requirements, including related manuscripts and AI-assisted writing. The two drafts share a platform. The ESL study concerns host-visible optical filtering, while the CAL study concerns resident reuse and prediction errors. Neither has been submitted.

Source revision
https://github.com/dragonlord1129/Unified-memory-architecture/tree/34a24d043ceac3ce1fc6689ed8da334b565cf53c

Local data
Run python3 data/check.py to check the principal measurements. To regenerate plots, run python3 data/plot.py with NumPy and Matplotlib installed. Recompile the manuscript afterward.

The optical records come from fpga/pynq/study/figures. The executed FIR_Comparison.ipynb defines the waveform, tiling, validation and clock boundaries. Use the six timed repetitions in measurements.json, separate from the three later dashboard repetitions. The samples CSV is a secondary check of the common reconstruction. The route table uses results/stream/k24_100/summary.csv for the standalone builds. This archive does not include FPGA bitstreams.
Author instructions https://ieee-ceda.org/publication/esl/esl-author-instructions
