# SPDX-License-Identifier: GPL-3.0-or-later
# A guest as far as the firewall entrypoint asks: systemd, iptables, and a docker.service that only
# makes the chain Docker makes.
FROM ubuntu:24.04
RUN apt-get update && apt-get install -y --no-install-recommends systemd iptables python3 \
    && rm -rf /var/lib/apt/lists/*
RUN printf '%s\n' '[Service]' 'Type=oneshot' 'RemainAfterExit=yes' \
    'ExecStart=/usr/sbin/iptables -N DOCKER-USER' > /etc/systemd/system/docker.service
CMD ["/usr/lib/systemd/systemd"]
