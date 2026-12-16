# source this: makes code/run_in_stack.sh and code/demonstrations/record_demo.sh join the simulation
export LIMO_STACK=limo-nav LIMO_NETWORK=limo_sim_ros LIMO_DISCOVERY=172.31.250.2:11811 ROS_DOMAIN_ID=97
export LOCAL_ROS_IMAGE=${LOCAL_ROS_IMAGE:-ros2-jazzy-limo:20260929} LIMO_SIM=1
