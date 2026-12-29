FROM ubuntu:22.04

# Latest stable LibreOffice from The Document Foundation.
# Bump these two args together when a new stable release is published:
# https://download.documentfoundation.org/libreoffice/stable/
ARG LIBREOFFICE_VERSION=26.8.3
ARG LIBREOFFICE_SERIES=26.8

# Metadata
LABEL org.opencontainers.image.title="LibreOffice DocExport Container"
LABEL org.opencontainers.image.description="Pre-built container with LibreOffice Writer and DocExport extension for document conversion"
LABEL org.opencontainers.image.source="https://github.com/peerf-eco/EcoDocs"

# Set UTF-8 locale for proper Cyrillic text handling
ENV LC_ALL=C.UTF-8
ENV LANG=C.UTF-8
ENV LANGUAGE=C.UTF-8
ENV DEBIAN_FRONTEND=noninteractive

# Install base dependencies and the shared libraries the TDF LibreOffice
# packages load at runtime (apt does not pull all of them automatically).
# Fonts keep the converted documents close to the original Word layout:
# Carlito/Caladea are metric-compatible with Calibri/Cambria.
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    python3 \
    python3-pip \
    git \
    openssh-client \
    fonts-liberation \
    fonts-dejavu-core \
    fonts-crosextra-carlito \
    fonts-crosextra-caladea \
    libnss3 \
    libxinerama1 \
    libxcursor1 \
    libxrandr2 \
    libxrender1 \
    libxfixes3 \
    libxi6 \
    libxtst6 \
    libcups2 \
    libsm6 \
    libice6 \
    libglib2.0-0 \
    libx11-6 \
    libxext6 \
    libxcb1 \
    libgl1 \
    libegl1 \
    libfreetype6 \
    libfontconfig1 \
    libcairo2 \
    libcurl4 \
    libxml2 \
    libxslt1.1 \
    liblcms2-2 \
    libdbus-1-3 \
    && rm -rf /var/lib/apt/lists/*

# Install LibreOffice Writer (latest stable, not the old Ubuntu distro package)
RUN set -eux; \
    curl -fsSL -o /tmp/lo.tar.gz \
      "https://download.documentfoundation.org/libreoffice/stable/${LIBREOFFICE_VERSION}/deb/x86_64/LibreOffice_${LIBREOFFICE_VERSION}_Linux_x86-64_deb.tar.gz"; \
    tar -xzf /tmp/lo.tar.gz -C /tmp; \
    apt-get update; \
    apt-get install -y --no-install-recommends /tmp/LibreOffice_${LIBREOFFICE_VERSION}.*/DEBS/*.deb; \
    ln -sf "/opt/libreoffice${LIBREOFFICE_SERIES}/program/soffice" /usr/local/bin/soffice; \
    ln -sf "/opt/libreoffice${LIBREOFFICE_SERIES}/program/unopkg" /usr/local/bin/unopkg; \
    rm -rf /var/lib/apt/lists/* /tmp/LibreOffice_* /tmp/lo.tar.gz

# Configure SSH for GitHub
RUN mkdir -p /root/.ssh && \
    ssh-keyscan -t rsa,ed25519 github.com >> /root/.ssh/known_hosts && \
    chmod 700 /root/.ssh && \
    chmod 644 /root/.ssh/known_hosts

# Install Python packages and clean pip cache
RUN pip3 install --no-cache-dir frontmatter

# Copy and install DocExport extension
COPY DocExport.oxt /tmp/DocExport.oxt

# Install the required LibreOffice Writer macro library (DocExport) in the
# shared context, exactly as the legacy container did.
# Clean any stale cache first so the extension is registered exactly once.
RUN rm -rf "/opt/libreoffice${LIBREOFFICE_SERIES}/share/uno_packages/cache/"* 2>/dev/null || true && \
    rm -rf /root/.libreoffice 2>/dev/null || true && \
    unopkg add --shared /tmp/DocExport.oxt && \
    rm /tmp/DocExport.oxt

# Verify LibreOffice and extension
RUN soffice --version
RUN unopkg list --shared | grep -i docexport || (echo "ERROR: Extension not installed" && exit 1)

# Set working directory
WORKDIR /workspace
