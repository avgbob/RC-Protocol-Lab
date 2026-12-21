# Hosted lab image. Not a GPU image and not a firmware-control image.
# Build context is the repository root:
#   docker build -f hopdiag-ng/hosted/Dockerfile .
# This file was not built in the environment that added it. See TEST_RESULTS.md.
FROM python:3.12.8-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN useradd --uid 10001 --create-home --shell /usr/sbin/nologin lab \
 && mkdir -p /var/lib/protocol-lab \
 && chown 10001:10001 /var/lib/protocol-lab

WORKDIR /opt/lab
COPY hopdiag/3.0/tools/hopdiag_host /opt/lab/hopdiag/3.0/tools/hopdiag_host
COPY hopdiag/3.1/tools/hopdiag_host /opt/lab/hopdiag/3.1/tools/hopdiag_host
COPY hopdiag/3.2/tools/hopdiag_host /opt/lab/hopdiag/3.2/tools/hopdiag_host
COPY hopdiag/3.3/tools/hopdiag_host /opt/lab/hopdiag/3.3/tools/hopdiag_host
COPY hopdiag/3.4/tools/hopdiag_host /opt/lab/hopdiag/3.4/tools/hopdiag_host
COPY hopdiag/3.4.1/tools/hopdiag_host /opt/lab/hopdiag/3.4.1/tools/hopdiag_host
COPY hopdiag-ng/app/hopdiag_log_analyze.py /opt/lab/hopdiag-ng/app/hopdiag_log_analyze.py
COPY hopdiag-ng/app/ui.html /opt/lab/hopdiag-ng/app/ui.html
COPY hopdiag-ng/hosted /opt/lab/hopdiag-ng/hosted
COPY hopdiag-ng/host/irx4/link.py /opt/lab/hopdiag-ng/host/irx4/link.py
COPY hopdiag-ng/host/capture_ng/experiment_plan.py /opt/lab/hopdiag-ng/host/capture_ng/experiment_plan.py
COPY hopdiag-ng/host/tests/data/hopdiag_one_trial.lines /opt/lab/hopdiag-ng/host/tests/data/hopdiag_one_trial.lines

USER 10001:10001
EXPOSE 8080
# CMD, not ENTRYPOINT. Compose replaces this with the API (--no-worker) or the
# worker. An ENTRYPOINT would prepend the server to both, so the worker would
# never start.
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD ["python3", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/api/ready', timeout=3)"]
CMD ["python3", "/opt/lab/hopdiag-ng/hosted/server.py"]
