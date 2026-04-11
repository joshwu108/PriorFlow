# --- Stage 1: Build frontend assets ---
FROM node:20-slim AS frontend-build

WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# --- Stage 2: Python backend ---
FROM python:3.12-slim

WORKDIR /app

# Install Python dependencies
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Copy backend source
COPY server/ server/
COPY agents/ agents/
COPY tools/ tools/
COPY shared/ shared/
COPY data/ data/

# Copy built frontend into the image
COPY --from=frontend-build /app/frontend/dist frontend/dist

# Create output directory for agent artifacts
RUN mkdir -p output

EXPOSE 8000

CMD ["uvicorn", "server.main:app", "--host", "0.0.0.0", "--port", "8000"]
