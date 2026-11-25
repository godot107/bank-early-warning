# Pipeline image for the Container Apps job that Data Factory runs (pipeline/run_step.py <step>).
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
RUN apt-get update && apt-get install -y --no-install-recommends libltdl7 libkrb5-3 libgssapi-krb5-2 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt /app/requirements.txt
COPY pipeline/requirements.txt /app/pipeline/requirements.txt
RUN pip install -r /app/pipeline/requirements.txt
COPY src /app/src
COPY sql /app/sql
COPY config /app/config
COPY powerbi/base /app/powerbi/base
COPY pipeline/run_step.py /app/pipeline/run_step.py
RUN useradd -m runner && mkdir -p /app/data /app/reports /app/private && chown -R runner /app
USER runner
ENTRYPOINT ["python", "pipeline/run_step.py"]
