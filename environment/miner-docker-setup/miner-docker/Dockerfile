# syntax=docker/dockerfile:1
FROM ubuntu:20.04

# ---- Base setup -----------------------------------------------------------
ENV DEBIAN_FRONTEND=noninteractive \
    TZ=Etc/UTC \
    DOTNET_ROOT=/usr/share/dotnet \
    PATH="/usr/share/dotnet:${PATH}"

RUN apt-get update && apt-get install -y --no-install-recommends \
        python3.8 python3-pip python3.8-venv \
        wget curl ca-certificates libicu66 libssl1.1 \
        && rm -rf /var/lib/apt/lists/*

# ---- .NET 5.0 runtime -------------------------------------------------
# .NET 5 is out of support, so it's no longer on packages.microsoft.com or
# the "supported tags" list on MCR. Microsoft's dotnet-install script still
# pulls historical releases straight from their CDN, which is the most
# reliable way to get it today.
RUN curl -sSL https://dot.net/v1/dotnet-install.sh -o /tmp/dotnet-install.sh \
    && chmod +x /tmp/dotnet-install.sh \
    && /tmp/dotnet-install.sh --channel 5.0 --runtime dotnet --install-dir /usr/share/dotnet \
    && rm /tmp/dotnet-install.sh

# ---- Python dependencies ---------------------------------------------------
# requirements.txt pins old versions (torch 1.8.1, scikit-learn 0.24.1, etc.)
# that only have wheels for Python <=3.8, hence Ubuntu 20.04 above.
COPY MINER/requirements.txt /tmp/requirements.txt
RUN python3.8 -m pip install --no-cache-dir --upgrade pip \
    && python3.8 -m pip install --no-cache-dir -r /tmp/requirements.txt \
    && python3.8 -m pip install --no-cache-dir pyyaml==6.0.1

# ---- Project ---------------------------------------------------------
# The Python code hardcodes the "/home/MINER" absolute path throughout
# (attention.py, generation.py, datacollect.py, restler.py), so the project
# MUST live at exactly this path.
COPY MINER /home/MINER
WORKDIR /home/MINER

RUN chmod +x /home/MINER/restler_bin_atten/restler/Restler \
    && chmod +x /home/MINER/restler_bin_atten/compiler/Restler.CompilerExe \
    && chmod +x /home/MINER/restler_bin_atten/resultsAnalyzer/Restler.ResultsAnalyzer

ENTRYPOINT ["/bin/bash"]
