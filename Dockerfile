FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt requirements-web.txt ./
RUN pip install --no-cache-dir -r requirements.txt
RUN pip install --no-cache-dir -r requirements-web.txt
COPY app.py web_research.py index.html login.html manifest.webmanifest sw.js icon.png LOOTVAULT.ico overlay.html ./
COPY qrcode ./qrcode
ENV LOOTVAULT_DATA=/data LOOTVAULT_HOST=0.0.0.0
EXPOSE 8765
VOLUME ["/data"]
CMD ["python","app.py"]
