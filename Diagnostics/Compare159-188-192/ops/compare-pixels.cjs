const {RTB,DEL,D}=process.env,sharp=require(RTB+'/node/node_modules/sharp'),fs=require('fs');
(async()=>{
 const coords=[['07',2018,1412],['21',2018,1412],['08',963,241],['07',2506,1728]];
 const options=process.argv[2]==='repeat',ms=['native','native','native','balanced'];
 const list=options?[[188,'run1'],[192,'run1'],[188,'repeat'],[192,'repeat']]:[[188,'run1'],[192,'run1']];
 const inputs=[];
 for(let [idx,[id,x,y]] of coords.entries()){
   for(let [col,[version,r]] of list.entries()){
     const input=await sharp(D+'/raw/'+version+'/'+ms[idx]+'/'+r+'/photos/data/'+id+'.png').extract({left:x-110,top:y-65,width:220,height:130}).resize(440,260,{kernel:'nearest'}).png().toBuffer();
     inputs.push({input,left:col*442,top:idx*262});
   }
 }
 await sharp({create:{width:442*list.length-2,height:1046,channels:3,background:'#101821'}}).composite(inputs).png().toFile(D+'/tmp/peak'+(options?'_test':'')+'.png');
})()
