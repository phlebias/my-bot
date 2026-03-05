FROM mcr.microsoft.com/playwright/python:v1.41.0-jammy

# Set working directory
WORKDIR /app

# Install dependencies first for better caching
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Also force Playwright browser installation just in case it's missing entirely from the system
RUN playwright install chromium

# Copy the rest of the application
COPY . .

# Run the agent
CMD ["python", "-u", "agent.py"]
