# One-shot CLI. This image is not an HTTP server and it is not a hosted deployment.
# The localhost application is hopdiag-ng/app/hdng_app.py. No hosted HTTP image is
# defined here because that configuration has not been run.
FROM python:3.12-slim
WORKDIR /src
COPY hopdiag /src/hopdiag
COPY hopdiag-ng/app/hopdiag_log_analyze.py /src/hopdiag-ng/app/hopdiag_log_analyze.py
ENTRYPOINT ["python3", "/src/hopdiag-ng/app/hopdiag_log_analyze.py"]

