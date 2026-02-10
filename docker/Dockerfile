# Build pip dependencies
FROM python:3.14-slim-trixie AS pip-builder

RUN apt-get update && \
    apt-get install -y build-essential

COPY ./src/requirements.txt /opt/wgerinys/src/requirements.txt

RUN pip3 install --upgrade pip --root-user-action=ignore && \
    pip3 install -r /opt/wgerinys/src/requirements.txt --root-user-action=ignore

# Use a small Debian base image for our image.
FROM python:3.14-slim-trixie AS final

RUN mkdir -p /opt/wgerinys/src

COPY --from=pip-builder /usr/local/lib/python3.14/site-packages/ /usr/local/lib/python3.14/site-packages/

RUN ls -la /opt/wgerinys/src/

COPY ./src /opt/wgerinys/src

WORKDIR /opt/wgerinys/src

ENTRYPOINT ["python3", "main.py"]
