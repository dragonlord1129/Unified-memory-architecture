"""Run on the KD240 ARM CPU. Same quantized input and FIR as FIR_Comparison."""
import hashlib
import json
import platform
from time import perf_counter_ns
import numpy as np

def require(ok, message):
    if not ok:
        raise ValueError(message)

rng = np.random.default_rng(512)
nsym, fs, km, rate = 4096, 64e9, 800, 32e9
D, wavelength, c0 = 17e-6, 1550e-9, 299792458
beta2 = -D * wavelength**2 / (2*np.pi*c0)
bits = rng.integers(0, 2, (2, nsym))*2-1
symbols = (bits[0] + 1j*bits[1])/np.sqrt(2)
# Ideal periodic Nyquist interpolation at two samples per symbol.
spectrum = np.fft.fftshift(np.fft.fft(symbols))
tx = 2*np.fft.ifft(np.fft.ifftshift(np.pad(spectrum, nsym//2)))
assert np.allclose(tx[::2], symbols)
omega = 2*np.pi*np.fft.fftfreq(len(tx), 1/fs)
H = np.exp(-0.5j*beta2*km*1000*omega**2)
rx = np.fft.ifft(np.fft.fft(tx)*H)
lags = np.arange(-256, 256)
h = np.fft.ifft(H.conj())[lags]
start = 3840
target = tx[start:start+512]
impaired = rx[start:start+512]
window = rx[start-255:start+512+256]
ideal = np.convolve(window, h, 'valid')
def evm(z):
    return 100*np.linalg.norm(z-target)/np.linalg.norm(target)
def errors(z):
    a, b = z[::2], target[::2]
    return int(np.count_nonzero((a.real>0)!=(b.real>0)) +
               np.count_nonzero((a.imag>0)!=(b.imag>0)))
def components(z):
    return np.stack([z.real,z.imag])
sx = 64 / np.max(np.abs(components(window)))
sh = 30000 / (4*64*np.max(np.abs(components(h))))
xq = np.rint(components(window)*sx).astype(np.int64)
hq = np.rint(components(h)*sh).astype(np.int64)
bound = 4*np.abs(xq).max()*np.abs(hq).max()
require(bound < 32768, 'Partial sum may wrap')
def dot(a,b):
    return np.convolve(xq[a], hq[b], 'valid')
reference = np.stack([dot(0,0)-dot(1,1), dot(0,1)+dot(1,0)])
def decode(y):
    return (y[0]+1j*y[1])/(sx*sh)

def fixed():
    y = np.stack([dot(0,0)-dot(1,1), dot(0,1)+dot(1,0)])
    return decode(y), y

def floating():
    return np.convolve(window, h, 'valid'), None

def benchmark():
    expected = '7c3a77e5ca0c6ef95685df37fbc97e93346503875be734190cab5816880fca8c'
    report = dict(machine=platform.machine(), python=platform.python_version(),
                  numpy=np.__version__, warmups=5, samples=512, taps=512,
                  output_sha256=expected)
    for fn in (fixed, floating):
        times = []
        for i in range(65):
            t = perf_counter_ns()
            z, y = fn()
            elapsed = perf_counter_ns() - t
            if i >= 5:
                times.append(elapsed)
            if y is not None:
                require(hashlib.sha256(y.astype('<i8').tobytes()).hexdigest()==expected, 'Hardware digest mismatch')
            else:
                np.testing.assert_array_equal(z, ideal)
        report[fn.__name__] = dict(ns=times, median_ms=float(np.median(times)/1e6),
                                   evm_pct=float(evm(z)), bit_errors=errors(z))
    return report

if __name__ == '__main__':
    print(json.dumps(benchmark(), indent=2))
