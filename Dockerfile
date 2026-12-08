# syntax=docker/dockerfile:1

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# OpenCV (headless) требует libglib/libgomp, а для MP4-экспорта нужен
# моноширинный шрифт — в slim-образе его нет.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libglib2.0-0 \
        libgomp1 \
        fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY pyproject.toml README.md LICENSE ./
COPY ascii_gen ./ascii_gen
COPY examples ./examples

RUN pip install --no-cache-dir --no-deps .

RUN useradd --create-home --uid 1000 app
USER app

EXPOSE 8765

ENTRYPOINT ["python", "-m", "ascii_gen"]
CMD ["studio", "--host", "0.0.0.0", "--port", "8765", "--no-browser"]
