FROM python:3.12-slim
WORKDIR /src
COPY hopdiag /src/hopdiag
COPY hopdiag-ng/app/hopdiag_log_analyze.py /src/hopdiag-ng/app/hopdiag_log_analyze.py
ENTRYPOINT ["python3", "/src/hopdiag-ng/app/hopdiag_log_analyze.py"]
