"""Model-independent detector decoding and color controls with the private vision environment."""
import numpy as np
from instruction import boxes, color_evidence

if __name__ == '__main__':
    rows = np.zeros((4,84), dtype=np.float32)
    rows[:,:4] = [[20,40,90,120], [23,41,90,120], [180,90,260,150], [10,10,20,20]]
    rows[:,45] = [.90,.85,.82,.4]  # class 41 = cup
    detections = boxes(rows, (0,40,320,240))
    assert len(detections) == 2 and {c['side'] for c in detections} == {'left','right'}
    frame = np.zeros((32,32,3), dtype=np.uint8)
    for pixel, expected in [([255,0,0],'blue'),([0,0,255],'red'),([100,100,100],None)]:
        frame[:] = pixel
        assert color_evidence(frame,[0,0,1,1])['color'] == expected
    frame[:,:16] = [255,0,0]
    frame[:,16:] = [0,0,255]
    assert color_evidence(frame,[0,0,1,1])['color'] is None
    assert color_evidence(frame,[0,0,.1,.1])['color'] is None
    print('Passed detector overlap, separate candidates, confidence, blue, red, neutral, mixed and small-region controls.')
