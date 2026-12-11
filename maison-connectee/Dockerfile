FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY maison ./maison
ENV MAISON_DATA=/data/maison.json
VOLUME /data
EXPOSE 8080
CMD ["python", "-m", "maison", "serve"]
