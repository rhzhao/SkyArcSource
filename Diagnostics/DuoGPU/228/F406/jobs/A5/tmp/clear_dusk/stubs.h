
#define TAIL const Globals&, metal::texture2d<float,0>, metal::sampler
inline metal::float3 sky_from(metal::float3 w,metal::float3 r,TAIL,metal::texture2d<float,0>){return metal::mk3(.3f+.2f*r.x,.4f+.3f*r.y,.5f+.1f*r.z);}
inline metal::float3 fog(metal::float3 c,metal::float3 p,TAIL,metal::texture2d<float,0>,metal::texture2d<float,0>){return c;}
inline metal::float3 water_radiance(metal::float3 p,metal::float3 r,float d,TAIL,metal::texture2d<float,0>,metal::texture2d<float,0>,const type_15&,int,int,const type_15&,int,metal::texture2d<float,0>,const _mslBufferSizes&){return metal::mk3(.3f+.2f*r.x,.4f+.3f*r.y,.5f+.1f*r.z);}
inline metal::float3 twilight_distance(metal::float3,metal::float3,TAIL,metal::texture2d<float,0>){return metal::mk3(.1f);}
inline metal::float3 marine_scatter(metal::float3,const Globals&){return metal::mk3(.1f);}
inline float flight_sun(metal::float3,const Globals&,metal::depth2d<float,0>,metal::sampler){log_('f',0,0);return ch.sun[0];}
inline float town_sun(metal::float3,float d,const Globals&,int,const type_15&,const type_15&,const _mslBufferSizes&){log_('t',d,0);return ch.sun[1];}
inline float detail_sun(metal::float3 p,float d,const Globals&,int){log_('d',p.y,d);return ch.sun[2];}
inline float crown_sun(metal::float3,float d,const Globals&,metal::sampler,metal::depth2d<float,0>){log_('c',d,0);return ch.sun[3];}
inline float district_shadow(metal::float3,const Globals&,metal::sampler,metal::depth2d<float,0>){return ch.sun[1];}
inline Bounce reefHit(metal::float3,metal::float3,float l,const Globals&,int,const type_15&,const _mslBufferSizes&){log_('r',l,0);return Bounce{l,{},metal::mk3(.2f),ch.sun[2]};}
inline Bounce flying(metal::float3,metal::float3 r,Bounce b,const Globals&,const type_15&,int,const _mslBufferSizes&){log_('a',r.x,b.d);return ch.air<b.d?Bounce{ch.air,{},metal::mk3(.7f,.1f,.2f),1.0f}:b;}
inline CityHit city_ray(metal::float3 p,metal::float3 r,float l,const Globals&,int,const type_15&,const _mslBufferSizes&){log_('C',l,r.y);return CityHit{ch.city<l?ch.city:l,{},metal::mk3(0.f,0.f,1.f),metal::mk4(.4f)};}
inline metal::float2 reliefHit(metal::float3 p,metal::float3 r,float l,float b,int){log_('R',l,b);return ch.land<l?metal::mk2(ch.land,3.f):metal::mk2(l,-1.f);}
inline metal::float3 building_light(metal::float3 o,metal::float3 r,CityHit h,float f,float d,TAIL,metal::texture2d<float,0>){shades++;return metal::mk3(h.d*1e-3f,f,d*1e-4f)+.1f*(o+r);}
inline Bounce terrainReturn(metal::float3 p,metal::float3 r,float h,bool,TAIL,metal::texture2d<float,0>,metal::texture2d<float,0>){return Bounce{h,{},metal::mk3(.2f,.3f,h*1e-4f),1.f-metal::smoothstep(8200.f,12600.f,h)};}
