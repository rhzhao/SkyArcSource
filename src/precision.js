// A 0.38 m near plane loses about 1.4 m per depth step at 3 km on
// a 24-bit depth buffer. Reserve close space only for nearby objects.
// The cockpit overlay has a separate projection. Keep the exterior,
// wings and near-side vapour safely in front of the clip plane.
export function sceneNear(agl,aircraftDistance=Infinity){
  const clearance=Math.max(.38,aircraftDistance-13.8)
  return Math.min(48,clearance,Math.max(.38,agl*.24))
}
