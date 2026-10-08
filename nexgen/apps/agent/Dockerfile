FROM cgr.dev/chainguard/python:latest-dev AS build

WORKDIR /build

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV VIRTUAL_ENV=/tmp/venv
ENV PATH=/tmp/venv/bin:$PATH

COPY requirements.txt ./
RUN python -m venv "$VIRTUAL_ENV" \
	&& "$VIRTUAL_ENV/bin/python" -m pip install --no-cache-dir -r requirements.txt \
	&& "$VIRTUAL_ENV/bin/python" -m pip uninstall -y setuptools

FROM cgr.dev/chainguard/python:latest

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV VIRTUAL_ENV=/tmp/venv
ENV PATH=/tmp/venv/bin:$PATH

COPY --from=build /tmp/venv /tmp/venv
COPY app ./app

EXPOSE 8000

ENTRYPOINT ["/tmp/venv/bin/python"]
CMD ["app/main.py", "--serve"]
