# pypeto
`pypeto` is a PyQt-based application designed for managing control screens for EPICS (Channel Access and PVAccess) and LiteServer devices. The architecture is modular, allowing for easy integration of various control pages through a tabbed interface.

- **Data Flow**:
  - The application communicates with EPICS and LiteServer devices to fetch and display process variables in real-time.
  - Configuration files are Python scripts that define the behavior and layout of control screens.

Features:
  - Control of EPICS PVs and LiteServer PVs.
  - Tabbed interface: manage multiple control pages from a single window.
  - Advanced widgets, including arrays of multi-stage LEDs and sliders.
  - AI-assisted page generation for EPICS PVAccess.
  - Configuration files are Python scripts.
  - A single configuration file can be used for multiple similar devices.
  - Snapshots: control page settings can be saved and selectively restored from saved snapshots.
  - Plotting of selected cells using pvplot.
  - Merged cells; adjustable row and column sizes, fonts, and colors.
  - Content-driven cell coloring.
  - Slicing of vector parameters.
  - Embedding displays from other programs into a range of cells.

![simScope](./docs/peakSimPlot.jpg)

## Examples:
### Control of a simulated oscilloscope from EPICS PVAccess infrastructure:<br>
Start server for a simulated image generator
```
python -m epicsdev.imagegen -r30
```
Start control page from [config/imagegen_pp.py](https://github.com/eicorg/epicsdev/blob/main/config/imagegen_pp.py):
```
python -m pypeto -c config -f imagegen_pp
```
### Control of a peak simulator from LiteServer infrastructure,
for more detalis see ![tests](./test/README.md):<br>
```
# Start the liteServer of a peak simulator
python -m liteserver.device.litePeakSimulator -i localhost -p9701
# Start control page ./test/simScope_pp.py
python -m pypeto -c test -f peakSimLocal
```

### Control of a simulated oscilloscope from EPICS Channel Access infrastructure 
[link](https://epics.anl.gov/modules/soft/asyn/R4-38/asynDriver.html#testAsynPortDriverApp):<br>
`python -m pypeto -c test -fsimScope -e`


