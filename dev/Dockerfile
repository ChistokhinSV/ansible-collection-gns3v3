# Dev image for ansible-test: sanity, unit and integration tests of the collection.
# Build: docker build -t gns3v3-collection-dev dev
FROM python:3.13-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends git openssh-client rsync shellcheck \
    && rm -rf /var/lib/apt/lists/*

ARG ANSIBLE_CORE_VERSION=2.22.1
RUN pip install --no-cache-dir \
        "ansible-core==${ANSIBLE_CORE_VERSION}" \
        "gns3v3>=0.4.0" \
        "antsibull-changelog==0.38.0"

COPY gns3_env.py /usr/local/lib/gns3_env.py
COPY entrypoint.sh /usr/local/bin/collection-test
RUN chmod 0755 /usr/local/bin/collection-test

ENTRYPOINT ["collection-test"]
CMD ["sanity"]
