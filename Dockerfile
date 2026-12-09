FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY pyproject.toml README.md ./
COPY sapd_review ./sapd_review
COPY tests ./tests
RUN pip install --no-cache-dir .

# Review data live outside the image: mount a folder on /data
WORKDIR /data
ENTRYPOINT ["sapd-review"]
CMD ["--help"]
