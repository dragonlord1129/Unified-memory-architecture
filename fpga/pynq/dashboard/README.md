# Live KD240 FIR dashboard

The dashboard serves an HTML page directly from the board. Its native ARM64 driver writes the same AXI4-Lite registers used by the [PYNQ notebook](../study/FIR_Comparison.ipynb). All hardware requests are serialized. The page also displays the saved notebook with expandable code and eleven figures.

## Recreate the demo

Use a KD240 running a healthy, writable Ubuntu 22.04 Kria PYNQ installation. The measured system used PYNQ 3.0.1. You need an AArch64 Linux GCC toolchain, NumPy, the Linux FPGA manager, access to /dev/mem and the published [overlay pairs](../study/). No Vivado build is needed. Use only a trusted checkout. The launcher needs root to program the FPGA and access its registers.

1. Connect the PC directly to the board. On an isolated Ethernet link, assign the PC **192.168.50.10/24** and the board **192.168.50.20/24**, with no gateway. Choose an unused subnet. For example, from the board console run the following if eth0 has no address.

   ```bash
   sudo ip link set eth0 up
   sudo ip addr add 192.168.50.20/24 dev eth0
   ```

2. Copy the repository to the board. From the root of a local checkout on the PC, the following copies only the necessary directories.

   ```bash
   ssh ubuntu@192.168.50.20 'mkdir -p ~/fir'
   scp -r fpga/pynq/dashboard fpga/pynq/study ubuntu@192.168.50.20:fir/
   ```

3. On the KD240, stop any other FPGA clients, including active notebook kernels. Close auto play first. Confirm that the PYNQ Python path exists and that GCC is installed. Install the Ubuntu build-essential package if needed. Run these commands as the normal board user, using sudo only for the launcher.

   ```bash
   cd ~/fir/dashboard
   PY=/usr/local/share/pynq-venv/bin/python
   "$PY" build.py --board 192.168.50.20 --client 192.168.50.10
   sudo "$PY" start.py
   ```

4. Wait for **KD240 ready**. Open **http://192.168.50.20:9094/** on the PC. Use the numeric IP and the direct Ethernet connection. Leave the terminal open. The existing lab setup uses 198.168.1.20 and 198.168.1.10, the default build arguments. Those addresses are outside private IP space. Use the private example above for a new installation.

5. Choose **26 launches** and **27 launches**. Expect UMA to win by 39 cycles and overlapping DMA by 29 cycles, respectively. Both cores must return 512 correct words. The two banks share a resident overlay, so switching between these settings requires no FPGA programming.

6. Press **Run all three architectures**. The board pauses auto play, loads the optical overlay, executes 4,608 hardware batches and restores the dual overlay. Confirm all three rows show 512/512 and zero bit errors. Click a launch button again for fresh crossover counters. The notebook section is a saved run. Its code cells are available for inspection.

7. Wait for a completed request and stop the foreground server with Ctrl+C. The launcher removes its own RAM directory. The FPGA retains its last configuration. Reload the intended design explicitly before using another application.

The server has no login or TLS. It accepts the configured client IP, Host and request origin on an isolated link. Do not expose it to a shared network. The launcher verifies all four files, programs the dual design with PYNQ and sets PL0 to nominal 100 MHz. The native program uses Linux FPGA Manager to switch between the two matched designs and temporarily sets the firmware search directory to a root-owned directory in RAM. It expects an empty custom firmware path and full configuration mode. Do not run another programmer in parallel. If programming fails, stop the service, check the manager state and reload the dual overlay with PYNQ before retrying. Never force a remount on failing storage.

### Cross-compile on the PC

On a Linux PC with NumPy and an AArch64 Linux GCC cross-compiler, run the following instead of the board build. The tested cross-compiler was AMD GCC 13.4.0. Use the absolute compiler path if needed. Copy the executable after copying the two directories, then use the same start command on the board.

```bash
cd fpga/pynq/dashboard
python3 build.py --cc aarch64-linux-gnu-gcc --board 192.168.50.20 --client 192.168.50.10
scp kd240-demo ubuntu@192.168.50.20:fir/dashboard/
```

The published capture used an already running dual overlay and the native executable in RAM. The executable used for the capture had SHA-256 `16f29c88d86fd281ea28718f230fa916262d9dd96a238b9e835296065a8e5ea3`. The normal launcher uses a fixed private directory under /dev/shm/kd240-fir. The executable hash changes with the compiled firmware path, IP addresses or compiler. Keep the default RAM path when using start.py.

## Record results and regenerate figures

On the configured PC with Python 3.10+, NumPy and Matplotlib, pause auto play and run these from the repository root. The capture replaces results/raw.json after verifying the optical counters and both crossover settings. The plot command refreshes the CSV, PDFs and PNGs offline.

```bash
cd fpga/pynq/dashboard
BOARD_IP=192.168.50.20 python3 capture.py
python3 plot.py
```

[Raw responses](results/raw.json) · [Metrics](results/metrics.csv) · [Performance PDF](results/performance.pdf) · [Recovery PDF](results/recovery.pdf)

Each optical response stores a run number, then UMA, serial DMA and overlapping DMA rows, followed by the input and last recovered I/Q scatter data. Each row contains marker cycles, total active cycles, three elapsed times in microseconds, minimum correct count, maximum bit errors, maximum EVM in units of 0.0001 percent, GPU cycles, DMA cycles, simultaneous cycles and final batch ID. The two DMA schedules share a counter. The last two arrays store 256 I/Q pairs each, encoded as integers with offset 5000 and scale 1000 for plotting. Accuracy is computed before display rounding. The crossover arrays hold UMA and overlap rows, each with a batch ID, seven register counters in notebook order and 512 output words.

For each architecture the driver runs three frames in rotating order. Every frame uses the identical deterministic dispersive input and fixed-point filter from the notebook. The native timer covers ARM packing, AXI upload, polling, readback and 32-bit integer accumulation. Its worst-case sum is bounded by 256 × 29,952, within signed 32-bit range. Reference convolution, waveform synthesis, display, scaling, validation and FPGA reprogramming are outside the timer. Throughput equals 512 divided by median milliseconds in complex kSa/s. FPS equals 1,000 divided by median milliseconds. Timing is for this prototype and does not imply optical line-rate operation.

![Dispersed and recovered symbols with ideal QPSK centers](results/recovery.png)
