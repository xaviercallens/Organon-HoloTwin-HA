FROM python:3.11-slim

WORKDIR /app
COPY model/ ./model/
COPY simulator/ ./simulator/
COPY web/ ./web/

EXPOSE 8765
CMD ["python3", "-m", "simulator.server", "--host", "0.0.0.0", "--port", "8765"]
