exec(open('tmp/edit.py').read().split('change("patch.py"')[0])
change('v3_core.rs',('8192 - 2','8192 - 3'),('words.len() != len + 2 || words[0] != 1 || words[len + 1] != 2','words.len() != len + 3 || words[0] != 1 || words[len + 1..] != [1, 2]'),('both_controls_even_for_empty_batch','three_controls_even_for_empty_batch'),('&[1, 2], 0','&[1, 1, 2], 0'),('&[1, 0, 19, 2]','&[1, 0, 19, 1, 2]'),('vec![0; GROUP + 2]','vec![0; GROUP + 3]'),('words[GROUP + 1] = 2;', 'words[GROUP + 1] = 1;\n        words[GROUP + 2] = 2;'),('(GROUP + 1) * 8','(GROUP + 2) * 8'))
change('v3.rs',('    groups: BufWriter<File>,','    groups: BufWriter<File>,\n    controls: BufWriter<File>,'),('            Ok(Self {','''            let mut controls=BufWriter::new(File::create_new(dir.join("v3.controls.csv")).map_err(io)?);
            writeln!(controls,"serial,lane,group,first,len,head,indexed,tail").map_err(io)?;
            Ok(Self {
                controls,'''),('        size: [u32; 2],\n        period:', '        u:&super::frame::Uniforms,\n        size: [u32; 2],\n        period:'),('            &depth,\n            false,','            &depth,\n            false,u,false,'),('let words = readback(buf, records.len() + 2)?;', 'let words = readback(buf, records.len() + 3)?;\n            record_controls(&mut self.controls,serial,"VA",g,records.len(),&words)?;'),('words[records.len() + 1]', 'words[records.len() + 2]'),('        self.groups.flush().map_err(io)?;', '        self.groups.flush().map_err(io)?;\n        self.controls.flush().map_err(io)?;'),('        let _ = self.groups.flush();','        let _ = self.groups.flush();\n        let _ = self.controls.flush();'),('if n > GROUP + 2','if n > GROUP + 3'),('    draw: impl Fn(&RenderCommandEncoderRef, usize, &Slot),','''    u:&super::frame::Uniforms,
    indirect:bool,
    draw: impl Fn(&RenderCommandEncoderRef, usize, &Slot)->Result<(),&'static str>,'''),('    let mut buffers = Vec::new();','''    // A compact survey triangle through the same facade_vs PSO and indexed
    // encoder used for this lane. Reset only this private encoder's globals.
    let vertex=|x:f32,y:f32|[x.to_bits(),y.to_bits(),0.5f32.to_bits(),u32::from_ne_bytes([0,127,0,33]),0,0];
    let vertices=[vertex(-1.,-1.),vertex(3.,-1.),vertex(-1.,3.)];
    let v=buffer(d,bytemuck::cast_slice(&vertices)).ok_or("control vertex")?;
    let ix=buffer(d,bytemuck::cast_slice(&[0u32,1,2])).ok_or("control indices")?;
    let args=if indirect {Some(buffer(d,bytemuck::cast_slice(&[3u32,1,0,0,0])).ok_or("control args")?)}else{None};
    let mut control_u=*u;
    control_u.vp=glam::Mat4::IDENTITY.to_cols_array();
    control_u.origin=[0.;4];
    let bytes=bytemuck::bytes_of(&control_u);
    let mut buffers = Vec::new();'''),('8 * (records.len() + 2)', '8 * (records.len() + 3)'),('''            draw(e, start + j, s);
        }
        control(records.len() + 1, 2);''','''            if let Err(why)=draw(e,start+j,s){
                e.set_visibility_result_mode(MTLVisibilityResultMode::Disabled,0);
                e.end_encoding();
                return Err(format!("witness {}: {why}",start+j))
            }
        }
        e.set_vertex_bytes(1,bytes.len() as u64,bytes.as_ptr().cast());
        e.set_viewport(viewport(1.));
        e.set_scissor_rect(rect(1,1));
        query(records.len()+1);
        if let Err(why)=Geometry::v3_emit(e,&v,MTLIndexType::UInt32,&ix,0..3,args.as_deref().map(|a|(a,0))){
            e.set_visibility_result_mode(MTLVisibilityResultMode::Disabled,0);
            e.end_encoding();
            return Err(why.into())
        }
        control(records.len() + 2, 2);'''),('fn groups(n: usize)', '''fn record_controls(w:&mut impl Write,serial:u32,lane:&str,g:usize,len:usize,words:&[u64])->Result<(),String>{
    audit::controls(words,len)?;
    writeln!(w,"{serial},{lane},{g},{},{len},{},{},{}",g*GROUP,words[0],words[len+1],words[len+2]).map_err(io)
}

fn groups(n: usize)'''))
s=Path("patch.py").read_text()
s=s[:s.index('INDIRECT = ')] + '''EMIT = """    pub(super) fn v3_emit(e:&RenderCommandEncoderRef,v:&metal::BufferRef,ty:MTLIndexType,
        buf:&metal::BufferRef,ix:Range<u32>,indirect:Option<(&metal::BufferRef,u64)>)->Result<(),&'static str> {
        let width=match ty {MTLIndexType::UInt32=>4u64,MTLIndexType::UInt16=>2u64};
        let offset=u64::from(ix.start)*width;
        if ix.is_empty() || ix.start%3!=0 || ix.end%3!=0 || offset%4!=0
            || u64::from(ix.end)*width>buf.length() || v.length()<24 {
            return Err("invalid indexed witness");
        }
        e.set_vertex_buffer(0,Some(v),0);
        if let Some((args,at))=indirect {
            // VB indirect
        }else{
            e.draw_indexed_primitives(MTLPrimitiveType::Triangle,ix.len() as u64,ty,buf,offset);
        }
        Ok(())
    }

"""
INDIRECT = """if at%20!=0 || at.checked_add(20).is_none_or(|end|end>args.length()) {
                return Err("invalid argument offset")
            }
            e.draw_indexed_primitives_indirect(MTLPrimitiveType::Triangle,ty,buf,0,args,at);"""
DIRECT = 'let _=(args,at);return Err("indirect disabled");'
V1_DRAW = """        enc.set_vertex_buffer(0, Some(&self.v), 0);
        enc.draw_indexed_primitives(MTLPrimitiveType::Triangle, ix.len() as u64, ty, buf, offset);
        Ok(())"""
V3_DRAW = """        Self::v3_emit(enc,&self.v,ty,buf,ix,None)"""


''' + s[s.index('def draw_tap('):]
Path("patch.py").write_text(s)
change("patch.py",("    return one(geometry,call,",'''    anchor='    pub fn draw(&self, enc: &RenderCommandEncoderRef, ix: Range<u32>) {'
    geometry=one(geometry,V1_DRAW,V3_DRAW)
    geometry=one(geometry,anchor,EMIT.replace('// VB indirect',DIRECT)+anchor)
    return one(geometry,call,'''),("""    geometry = one(geometry, anchor, INDIRECT+anchor)""",'''    geometry = one(geometry,DIRECT,INDIRECT)
    start=geometry.index('    pub(super) fn witness_draw219(')
    end=geometry.index('\\n    }',start)+6
    checked=geometry[start:end].replace('witness_draw219(', 'v3_indirect(').replace('ix: Range<u32>)','ix: Range<u32>, args:&metal::BufferRef,at:u64)')
    geometry=one(geometry,anchor,one(checked,'buf,ix,None)','buf,ix,Some((args,at)))')+'\\n'+anchor)'''),('state.issue(d,cmd,size,','state.issue(d,cmd,u,size,'),('state.finish(cmd,serial,&p.slots,&p.batches,p.vb)?;', 'state.finish(cmd,serial,&p.slots,&p.batches,p.vb,&mut self.controls)?;'))
s=Path('v3_vb.rs').read_text().replace('        size: [u32; 2],','        u:&super::super::frame::Uniforms,\n        size: [u32; 2],').replace('            true,\n            |e, _,','            true,u,false,\n            |e, _,').replace('            true,\n            |e, i,','            true,u,true,\n            |e, i,').replace('.v3_indirect(e, &full,','.v3_indirect(e,s.first..s.first+s.count, &full,').replace('        frame: Option<Frame>,','        frame: Option<Frame>,\n        controls:&mut impl Write,').replace('chunk.len() + 2','chunk.len() + 3').replace('chunk.len()+1','chunk.len()+2').replace('            let raw =','''            super::record_controls(controls,serial,"VB-D",g,chunk.len(),&a)?;
            super::record_controls(controls,serial,"VB-I",g,chunk.len(),&b)?;
            let raw =''')
Path('v3_vb.rs').write_text(s)
