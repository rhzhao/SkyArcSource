"""Verify D1/F230 compatibility before treating D1's draw ranges as an offline input."""
import csv,json
from hashlib import sha256
from pathlib import Path
import numpy as np
import extract as ex
D1=ex.A/'jobs/D1'
F=ex.A/'work/f230'
def main():
    rows=(D1/'frozen.sha256').read_text().splitlines()
    matched={}
    for key in ('graphics/src/world/kovik.rs','graphics/src/world/survey.rs',
                'graphics/src/apple/scene.rs','graphics/src/apple/geometry.rs',
                'graphics/src/apple/frame.rs','graphics/src/apple/route.rs',
                'graphics/src/apple/route/nora.rs','graphics/assets/atlas152/06.z'):
        prev=[row.split()[0] for row in rows if row.endswith('/'+key)]
        current=ex.digest(F/key)
        if prev!=[current]: raise ValueError(key)
        matched[key]=current
    pose=next(row for row in csv.reader((D1/'poses.csv').open()) if row[0]=='325')
    assert float(pose[1])==8.8
    np.testing.assert_array_equal(np.asarray(pose[3:6],np.float32),ex.ORIGIN)
    eye=(ex.ORIGIN+ex.EYE).astype(np.float64)
    np.testing.assert_allclose(eye,np.asarray(pose[6:9],np.float64),rtol=0.,atol=.0005)
    print(json.dumps(dict(inputs_matching_legacy_D1=matched,pose_D1_three_decimals=pose,
                          offline_eye=eye.tolist(),F_path=str(F),asset_sha256=ex.digest(ex.PACK)),
                     sort_keys=True,indent=2))
if __name__=='__main__': main()
