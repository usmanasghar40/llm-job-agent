FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Code, plus your CVs, profile.txt and searches.json if you created them
COPY . .

ENV DATA_DIR=/data
ENV PYTHONUNBUFFERED=1
VOLUME ["/data"]

CMD ["python", "-u", "-m", "bot.main"]
