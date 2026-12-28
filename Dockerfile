FROM python:3.13-slim

WORKDIR /app

# Install system dependencies for OpenCV
RUN apt-get update && apt-get install -y \
    git build-essential libjpeg-dev zlib1g-dev libtiff-dev libwebp-dev libfreetype6-dev liblcms2-dev libopenjp2-7-dev \
    libsm6 \
    libxext6 \
    libxrender-dev \
    libgomp1 \
    tesseract-ocr \
    tesseract-ocr-eng tesseract-ocr-jpn \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt
COPY scripts/install-pillow-backport.sh /tmp/install-pillow-backport.sh
RUN bash /tmp/install-pillow-backport.sh && rm /tmp/install-pillow-backport.sh
RUN python -m pip check

# Copy application
COPY gradeforge ./gradeforge
COPY tests ./tests
COPY CLAUDE.md PAYWALL_SETUP.md README.md ./

# Create data directory
RUN mkdir -p /data

# Set data directory
ENV GRADEFORGE_DATA_DIR=/data
# Parallelize by card side, avoiding nested BLAS/OpenMP thread pools.
ENV OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 OMP_THREAD_LIMIT=1

# Expose port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/').read()" || exit 1

ARG GIT_REVISION
ENV GRADEFORGE_BUILD_REVISION=${GIT_REVISION}

# Run app
CMD ["python", "-m", "uvicorn", "gradeforge.app:app", "--host", "0.0.0.0", "--port", "8000"]
