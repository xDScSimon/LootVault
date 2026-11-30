FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt requirements-web.txt ./
RUN python -m pip install --no-cache-dir --require-hashes -r requirements.txt -r requirements-web.txt
COPY VERSION.txt app.py vault_auth.py vault_inventory.py vault_transfer.py reset_password.py web_research.py ./
COPY index.html login.html overlay.html manifest.webmanifest sw.js icon.png LOOTVAULT.ico ./
COPY assets ./assets
ENV LOOTVAULT_DATA=/data LOOTVAULT_HOST=0.0.0.0 LOOTVAULT_ADVERTISE_LAN=0
EXPOSE 8765
VOLUME ["/data"]
CMD ["python", "app.py"]
