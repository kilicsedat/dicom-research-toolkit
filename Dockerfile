# Reproducible Linux environment for developing and testing DICOM Research Toolkit.
# NOT the distribution method for the desktop app (see docs/DOCKER.md).
FROM python:3.12-slim

# Libraries Qt/PySide6 and OpenCV need even when running headless.
RUN apt-get update && apt-get install -y --no-install-recommends \
        libgl1 libegl1 libxkbcommon0 libdbus-1-3 libfontconfig1 libglib2.0-0 \
        libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 \
        libxcb-render-util0 libxcb-shape0 libxcb-xkb1 libxkbcommon-x11-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    QT_QPA_PLATFORM=offscreen

# Install dependencies first so this layer is cached between code changes.
COPY requirements.txt requirements-dev.txt ./
RUN pip install --no-cache-dir -r requirements-dev.txt

COPY src ./src
COPY tests ./tests
COPY docs ./docs
COPY README.md ./

# Run as a non-root user.
RUN useradd --create-home appuser && chown -R appuser /app
USER appuser

# Default: run the test suite. Data is mounted at /data (read-only recommended).
CMD ["python", "-m", "pytest", "-q", "tests"]
