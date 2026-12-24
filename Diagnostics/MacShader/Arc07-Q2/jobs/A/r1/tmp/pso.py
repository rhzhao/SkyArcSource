import json,sys
n=sys.argv[1]; fc=None
attr=[("Float3",0),("Char4",12),("Float",16),("Short2",20)]
d={"libraries":{"paths":[{"label":"l","path":f"{n}.metallib"}]},
"pipelines":{"render_pipelines":[{
 "vertex_function":"alias:l#facade_vs","fragment_function":"alias:l#facade_fs",
 "vertex_descriptor":{"attributes":[{"format":f,"offset":o,"buffer_index":0} for i,(f,o) in enumerate(attr)],
   "layouts":[{"stride":24,"step_function":"PerVertex","step_rate":1}]},
 "color_attachments":[{"pixel_format":"BGRA8Unorm_sRGB"}],
 "depth_attachment_pixel_format":"Depth32Float"}]}}
open(f"{n}.mtlp-json","w").write(json.dumps(d,indent=1))
