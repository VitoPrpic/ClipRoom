FROM node:24-bookworm-slim AS frontend
WORKDIR /build
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY angular.json tsconfig.json ./
COPY src/ ./src/
RUN npm run build

FROM python:3.13-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates ffmpeg \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 cliproom
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py media.py youtube_fetch.py ./
COPY --from=frontend /build/dist/browser/ ./dist/browser/
USER cliproom
RUN python -c "import pytubefix; print('PyTubeFix', pytubefix.__version__)" \
    && python -m nodejs_wheel --version && ffprobe -version && ffmpeg -version
CMD ["python", "app.py"]
