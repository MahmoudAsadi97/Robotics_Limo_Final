# EXP_GUI_013 · View the robot's forward RGB camera

On limo003367, obtain one current 640 × 480 color frame from the forward-facing Orbbec Dabai and inspect it in a graphical viewer. This is a stationary observation in the integration phase. The previous supervised camera-only and camera-to-LeLaN runs validated this configuration. No scene changes or object measurements are needed. Leave the robot and its controls as found. [Verified camera profile](../EXP_RGB_005/proposal.md)

After the operator confirms supervision, check the Jetson, private checkout, expected camera USB identity and free device, existing controllers, container isolation and viewer rehearsal. Use the same nonroot, private camera-only capture as EXP_VLA_006, selecting 640 × 480 MJPEG and decoding one frame. It has an eight-second camera deadline and a four-second wait for a buffer. Feed the RGB pixels into a local dedicated viewer. Use RAM for display and remove its temporary frame after inspection. Keep only the test record and a short description of the scene. The capture environment exposes only the color camera. Chassis speed, yaw rate, travel and rotation are zero. No wheel commands, navigation, depth or LiDAR are required.

The operator remains beside the stationary robot with the immediate area clear and the normal local stop available. Cancel on an ownership or identity conflict. Stop on operator request, unexpected motion, lost supervision, timeout, invalid frame or failed GUI rendering. Close the camera after one frame, record whether the viewer displayed the matching pixels and verify release. There is no automatic second acquisition.

Do you approve this specific physical robot test, and are you physically present and ready to supervise it?
