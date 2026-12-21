FROM python:3.12-slim
WORKDIR /opt/lab
COPY hopdiag/3.1/tools/hopdiag_host/f35hd_analyze.py /opt/lab/f35hd_analyze.py
COPY hosted/analyzer/serve.py /opt/lab/serve.py
ENV ANALYZER_HOST=0.0.0.0
EXPOSE 8090
CMD ["python3", "/opt/lab/serve.py"]
