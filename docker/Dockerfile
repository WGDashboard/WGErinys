# Use a small Debian base image for our image.
FROM python:3.14-slim-trixie

RUN mkdir -p /opt/wgerinys/src

COPY ./src/requirements.txt /opt/wgerinys/src/requirements.txt

RUN pip3 install --upgrade pip && \
    pip3 install -r /opt/wgerinys/src/requirements.txt && \
    ls -la /opt/wgerinys/src/

COPY ./src /opt/wgerinys/src

ENTRYPOINT ["python3", "/opt/wgerinys/src/main.py"]