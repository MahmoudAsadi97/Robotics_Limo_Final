# Simulation image: the lab stack image that runs on LM-003367 (twist_mux, Nav2 collision monitor,
# limo_safety) plus Gazebo Harmonic and its ROS bridge. Software rendering (Mesa llvmpipe), no GPU.
#   docker build -t limo-nav-sim:harmonic simulation/docker
ARG BASE=limo_robot:latest
FROM ${BASE}
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
        ros-jazzy-ros-gz-sim ros-jazzy-ros-gz-bridge libegl1 libgl1-mesa-dri libglx-mesa0 \
    && rm -rf /var/lib/apt/lists/*
ENV GZ_PARTITION=limo_nav_sim
ENTRYPOINT []
CMD ["bash"]
