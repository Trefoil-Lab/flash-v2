# flash-v2

This software is intended for use in corona discharge or materials processing experiments. It provides GUI tools for controlling AC/DC power supplies, for collecting data from a multimeter, and for controlling a Eurotherm 2404.

# Installation
Regardless of the installation method, NI-VISA is needed to interface with the instruments.

## As Windows executable
Download the zip file for the desired version from the releases section of the GitHub page. Unzip it to somewhere you will remember. In the destination folder, there will be a `flash-v2.exe` file and a folder called `_internal`. Double click `flash-v2.exe` to run the program. Ignore and do not tamper with `_internal` - it contains necessary internal libraries.

## As Python project
This software is open source and so may be used from source. The [uv](https://docs.astral.sh/uv/) package/project manager is used to manage dependencies. Clone this repository, then cd into `flash-v2/` and run:

```sh
uv run main.py
```
For information on bundling into an executable, see [Packaging](#packaging).
# Usage
Upon launching this program, you will be greeted by the following menu:

![Main launcher menu](doc/launcher.png)

To run a tool, click on the corresponding button. Multiple tools can run at once, and the application will not exit until all windows have been closed.

## AC/DC power supplies

The interfaces for the AC and DC power supply tools are very similar.

![DC flash GUI](doc/dc_flash.png)

![AC flash GUI](doc/ac_flash.png)

To run an experiment:

1. Click the connect button. A dialog will open and prompt for experiment details and a data output directory. The experiment details are not required, but strongly recommended. They will be incorporated into the file name. Press OK to connect to the power supply.
![Connection dialog for flash experiments](doc/connection_dialog_flash.png)

1. Input the experiment parameters. The available parameters are explained [here](#parameters).

1. Click apply to synchronize experiment parameters with the power supply and internal state.

1. Click start to begin the experiment. Data will begin populating the graphs and will be saved to disk every ten seconds.

1. If any parameters need to be updated while the experiment is running, change the necessary parameters then press apply.

1. Press stop to stop the experiment. Power supply output will immediately be disabled.

If at any point the flash control window is closed, the experiment will automatically conclude.

### Parameters

| Parameter             | Function                                                               | Notes                                                       |
|-----------------------|------------------------------------------------------------------------|-------------------------------------------------------------|
| Sample Rate           | Interval in milliseconds between measurements                          |                                                             |
| E-field               | E-field in V/cm to be applied to the sample                            | The sample height is used to determine the voltage to apply |
| Frequency (AC only)   | Power supply output frequency in Hz                                    |                                                             |
| Current Density       | Whether current density is to be ramped up or held constant            | Current density is calculated using sample diameter         |
| Current Density Start | The initial current density in A/cm²                                   | Current density is calculated using sample diameter         |
| Current Density End   | If ramping, the target current density in A/cm²                        | Current density is calculated using sample diameter         |
| Current Density Rate  | If ramping, the rate at which to change the current density in A/cm²/s | Current density is calculated using sample diameter         |
| Height                | Height of the sample in cm                                             | Used to calculate E-field                                   |
| Diameter              | Diameter of the sample in cm                                           | Used to calculate current density                           |
| Pulse Enable          | Check to enable pulsed output                                          |                                                             |
| Pulse Period          | Period of the pulse in milliseconds                                    |                                                             |
| Duty Cycle            | Duty cycle of the pulse by percentage.                                 |                                                             |

Be careful when using pulsed output - the power supply can only handle so many commands per second. There is a tradeoff between pulse rate and sample rate.

## Multimeter

![Multimeter GUI](doc/multimeter.png)

To collect data from an experiment:

1. Specify the output folder and an experiment memo. The memo should have enough detail to remind you of the specifics of the experiment.

1. Press the connect button to connect to the multimeter. A dialog will open and prompt for the COM port the multimeter is connected to. If you do not know which COM port the multimeter is connected to, you can use the Windows [device manager](https://www.taltech.com/support/identify-com-port/) to find it. Enter the COM port number then press OK to connect.
![Connection dialog for the multimeter](doc/connection_dialog_multimeter.png)

1. Use the function dropdown to select the parameter to be measured. The auto zero checkbox tells the multimeter to auto zero when checked. Refer to the [manufacturer's manual](https://www.keysight.com/us/en/assets/9018-01063/user-manuals/9018-01063.pdf) to ensure the multimeter probes are properly wired and that the correct settings have been chosen for the application.

1. Click start to begin data collection. Data will begin populating the graph, and will be saved to disk every 10 seconds. The latest value will be displayed in the top right.

1. Press stop to stop the experiment. If desired, change any settings then press start to begin collecting data again.

If at any point the multimeter control window is closed, data collection will automatically be stopped. Data collection rate is determined by the capabilities of the multimeter.

## Eurotherm

![Eurotherm controller GUI](doc/eurotherm.png)

![Connection dialog for the Eurotherm](doc/connection_dialog_eurotherm.png)

![Segments configuration dialog for the Eurotherm](doc/segments_dialog_eurotherm.png)

![Example of segments configuration preview](doc/segments_preview_eurotherm.png)

# Architecture
## Flash

```mermaid
sequenceDiagram
    participant G as GUI
    participant C as Control Thread
    participant D as Supply Driver
    participant P as Process Thread
    participant S as Saver Thread

    G->>C: Set Parameters Signal
    C->>D: Set Voltage
    C->>G: Parameters Set Signal
    G->>C: Start Signal
    C->>D: Output Enable
    C->>P: Start
    C->>S: Start
    C->>G: Started Signal

    loop
        P->>D: Set Current
        P->>D: Measure
        D->>P: Supply Data
        P->>S: Sampler Data
        P->>C: Sampler Data
        C->>G: Sampler Data
    end

    G->>C: Stop Signal
    C->>D: Output Disable
    C->>P: Stop Event
    C->>S: Stop Event
    C->>G: Stopped Signal
```
## Multimeter
```mermaid
sequenceDiagram
    participant G as GUI
    participant C as Control Thread
    participant S as Saver Thread
    participant P as Sampler
    participant D as Multimeter Driver

    G->>C: Start Signal
    C->>S: Start
    C->>P: Start
    P->>D: Set Mode

    C->>G: Started Signal

    loop
        P->>D: Measure
        D->>P: Multimeter Data
        P->>S: Multimeter Data
        P->>C: Multimeter Data
        C->>G: Multimeter Data
    end

    G->>C: Stop Signal
    C->>P: Stop Event
    C->>S: Stop Event
    C->>G: Stopped Signal
```

## Packaging
[PyInstaller](https://pyinstaller.org/en/stable/) is used to package the application into an executable:
```sh
uv run pyinstaller --windowed --name flash-v2 main.py
```

# Future Work
## Short Term
- [ ] More complete architecture documentation
- [x] Support for Eurotherm 2400 series control over RS485 Modbus
- [ ] Add storage location prompt for Eurotherm controller (forgot)
- [ ] Additional error dialogs
- [ ] Common errors and how to resolve them
- [ ] Better console logging (use Python built-in)
## Long Term
- [ ] Integrate all control interfaces into single experiment timeline for better synchronization and control