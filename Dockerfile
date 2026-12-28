FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential python3-dev gcc g++ make pkg-config \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /grader
COPY . /grader
ENV PYTHONUNBUFFERED=1
CMD ["python", "-m", "validator.main", "--help"]
