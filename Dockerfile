FROM python:3.11-slim

LABEL maintainer="Eco-Loop Building Agents"
LABEL description="Autonomous Physical AI Smart Building Control Platform"

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy full project
COPY . .

# Create necessary directories
RUN mkdir -p logs database energyplus/output data reports videos

# Expose dashboard and MCP server ports
EXPOSE 8000 8001

# Default command: run demo + launch dashboard
CMD ["python", "run_demo.py"]
