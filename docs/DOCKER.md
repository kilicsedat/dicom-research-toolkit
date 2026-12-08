# Docker: what it is and is not good for

## Good for
- A reproducible environment with pydicom, SimpleITK, GDCM and PySide6 already installed.
- Running the test suite (UI tests use Qt's `offscreen` platform, so no display is needed).
- CI, and a clean place to measure performance with a documented, repeatable setup.
- Running the engine headless on a server or workstation (once a CLI exists).

## Not suitable for
- **Distributing the desktop app.** Researchers on macOS/Windows should get a normal installer;
  Docker adds installation complexity, and your spec says to minimise it.
- **Showing the GUI.** A container has no display by default; X11/VNC forwarding is awkward on
  Windows and macOS.
- **Building macOS or Windows packages.** PyInstaller does not cross-compile: the Mac app must be
  built on a Mac, the Windows installer on Windows. A Linux container only produces Linux binaries.

## Recommended split
1. Docker: development, tests, CI, headless processing.
2. Native PyInstaller builds on macOS and Windows (ideally in GitHub Actions runners) for release.

## Usage
    docker compose build
    docker compose run --rm test                       # run the tests
    DICOM_INPUT_DIR=/path/to/dicom docker compose run --rm shell

Input is mounted read-only and the container has no network at runtime. Note: with `network_mode: none`
the shell service cannot `pip install`; do installs at build time.

## Privacy note
Mounting a real dataset into a container is still local processing, but the host and Docker
configuration remain your responsibility. This does not by itself make a deployment HIPAA compliant.

## Status
These Docker files have NOT been built or run: this sandbox has the Docker CLI but no running Docker daemon, and no package installs.
The first `docker compose build` may need version or apt-package adjustments.
