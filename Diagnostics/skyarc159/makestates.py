from pathlib import Path
import re
t=Path('/tmp/skyarc159')
f=(t/'ref/include/AeroPhysicsCore.h').read_text()
def snake(s):
 s=re.sub(r'([A-Z]+)([A-Z][a-z])',r'\1_\2',s)
 return re.sub(r'([a-z0-9])([A-Z])',r'\1_\2',s).lower().replace('__','_')
name={'float':'f32','bool':'bool','simd_float3':'Vec3','simd_quatf':'Quat','uint32_t':'usize','unsigned':'u32','AeroIntegratorType':'Integrator','AeroSurfaceRole':'Role'}
out='//! State of one simulation instance. Quantities follow the game’s SI body frame.\nuse crate::math::{Quat, Vec3};\n'
for block, nm in re.findall(r'typedef struct __attribute__\(\(aligned\(16\)\)\) \{([^}]+)\} (\w+);',f):
 snm={'AeroAtmosphereState':'Air','AeroRigidBody':'Body','AeroAirfoilProfile':'Airfoil','AeroSurfaceElement':'Surface','AeroThruster':'Thruster','AeroFuelTank':'Tank','AeroMassAndFuelSystem':'Fuel','AeroLandingGear':'Gear','AeroControlInputs':'Inputs','AeroSASConfig':'Sas','AeroFlightTelemetry':'Telemetry','AeroVisualRigState':'Rig','AeroAircraftModel':'Model'}[nm];name[nm]=snm
 if snm=='Rig':pass
 out+='\n#[derive(Debug, Copy, Clone, Default)]\npub(crate) struct '+snm+' {\n'
 for row in block.splitlines():
  row=row.strip()
  if not row or row.startswith('//'):continue
  key,field=row.split(';')[0].split()
  field,_,size=field.partition('[')
  if field=='weaponBayOpenRatio':continue
  ty=name[key]
  if size:ty='['+ty+('; 12]' if 'SURFACES' in size else '; 4]')
  out+='    pub '+snake(field)+': '+ty+',\n'
 out+='}\n'
out+='''\n#[derive(Debug, Copy, Clone, Default, PartialEq, Eq)]
pub(crate) enum Integrator { #[default] Euler, Rk4 }
#[derive(Debug, Copy, Clone, Default, PartialEq, Eq)]
pub(crate) enum Role { #[default] LeftWing, RightWing, LeftStabilator, RightStabilator, LeftVerticalTail, RightVerticalTail, FuselageLiftBody, FuselageSideBody, Auxiliary }
'''
(t/'types.rs').write_text(out)
