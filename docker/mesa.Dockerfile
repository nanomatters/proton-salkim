ARG STEAMRT_IMAGE
FROM ${STEAMRT_IMAGE}

# Build the native Mesa shader tools for both Intel Vulkan drivers.
RUN apt-get -o APT::Update::Error-Mode=any update && \
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends --no-upgrade \
        llvm-19-dev libclang-19-dev libclang-cpp19-dev libllvmspirvlib-19-dev && \
    rm -rf /var/lib/apt/lists/*
