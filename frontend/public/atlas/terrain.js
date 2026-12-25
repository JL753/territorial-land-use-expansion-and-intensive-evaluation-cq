let dem=new Image(),heightData,geoView,zoom=1,dx=0,dy=0,tilt=true,labels=true,angle=0;
dem.onload=()=>{let c=document.createElement('canvas');c.width=590;c.height=486;let g=c.getContext('2d');g.drawImage(dem,0,0);heightData=g.getImageData(0,0,590,486).data;if(typeof render==='function'&&$('.stage'))mountMap()};dem.src='/atlas/elevation.png'
const lookup=(x,y)=>heightData?.[(Math.min(485,Math.max(0,Math.floor(y)))*590+Math.min(589,Math.max(0,Math.floor(x))))*4]||0;
function mountMap(){
 geoView?.dispose()
 const el=$('.terrain'),label=$('.labels')
 if(!el)return
 let canvas=document.createElement('canvas'),mask=document.createElement('canvas'),ctx=canvas.getContext('2d'),mg=mask.getContext('2d',{willReadFrequently:true}),paths=[];
 canvas.width=1770;canvas.height=1458;mask.width=590;mask.height=486;ctx.scale(3,3)
 for(let [i,d] of D.entries()){
 let p=new Path2D();d.r.forEach(r=>{r.forEach(([x,y],j)=>j?p.lineTo(x,y):p.moveTo(x,y));p.closePath()});paths.push(p);mg.fillStyle='rgb('+(i+1)+',0,0)';mg.fill(p,'evenodd')
 }
 let renderer,mesh,camera,tex,scene,flat,ray,group,shadow;
 if(tilt&&window.THREE)try{
 renderer=new THREE.WebGLRenderer({alpha:true,antialias:true});renderer.setPixelRatio(Math.min(2,devicePixelRatio));scene=new THREE.Scene();camera=new THREE.OrthographicCamera(-320,320,260,-260,1,2400);camera.position.z=1000;ray=new THREE.Raycaster();
 group=new THREE.Group();scene.add(group);tex=new THREE.CanvasTexture(canvas);tex.colorSpace=THREE.SRGBColorSpace;
 let geom=new THREE.PlaneGeometry(590,555,294,242),pos=geom.attributes.position
 for(let i=0;i<pos.count;i++)pos.setZ(i,lookup(pos.getX(i)+295,243-pos.getY(i)*486/555)*.095)
 mesh=new THREE.Mesh(geom,new THREE.MeshBasicMaterial({map:tex,alphaTest:.24,side:THREE.DoubleSide}));group.add(mesh)
 shadow=new THREE.Mesh(new THREE.PlaneGeometry(590,555),new THREE.MeshBasicMaterial({map:tex,alphaTest:.24,color:0x548899}));shadow.position.z=-7;group.add(shadow)
 el.replaceChildren(renderer.domElement)
 }catch(e){renderer=null}
 if(!renderer){flat=document.createElement('canvas');el.replaceChildren(flat)}
 let rect,s,ox,oy,other=document.createElement("canvas");other.width=1770;other.height=1458
 function project(x,y){
 if(renderer){let p=new THREE.Vector3(x-295,(243-y)*555/486,lookup(x,y)*.095).applyMatrix4(group.matrixWorld).project(camera);return [(1+p.x)*rect.width/2,(1-p.y)*rect.height/2]}
 return [ox+(x-295)*s,oy+(y-243)*s*1.14]
 }
 function draw(){
 rect=el.getBoundingClientRect();let w=rect.width,h=rect.height;if(!w||!h)return
 let compact=w<540;
 if(hover)hover.hidden=true;
 s=Math.min((w-(compact?26:62))/590,(h-(compact?106:75))/(renderer?442:555))*zoom
 ox=w*.49+dx;oy=h*.5+dy+(compact?-5:0)
 if(renderer){renderer.setSize(w,h);Object.assign(camera,{left:-ox/s,right:(w-ox)/s,top:oy/s,bottom:(oy-h)/s});camera.updateProjectionMatrix();group.rotation.set(-.68,0,angle);renderer.render(scene,camera)}
 else{flat.width=w*2;flat.height=h*2;flat.style.width=w+'px';flat.style.height=h+'px';let c=flat.getContext('2d');c.setTransform(2*s,0,0,2*s*1.14,ox*2,oy*2);c.drawImage(canvas,-295,-243,590,486);if(wipe){c.setTransform(2,0,0,2,0,0);let line=w*split/100;c.save();c.beginPath();c.rect(0,0,line,h);c.clip();c.clearRect(0,0,line,h);c.setTransform(2*s,0,0,2*s*1.14,ox*2,oy*2);c.drawImage(other,-295,-243,590,486);c.restore();c.fillStyle='#fff';c.fillRect(line-2,0,4,h);c.fillStyle='#117576';c.fillRect(line-1,0,2,h)}}
 let boxes=[];label.innerHTML=''
 for(let d of [district(),...D.filter(d=>d.c!==code).sort((a,b)=>+!![0,8,13,26,32,17,1,34,37].includes(D.indexOf(b)) - +!![0,8,13,26,32,17,1,34,37].includes(D.indexOf(a)))]){
 let selected=d.c===code||(fn===20&&pairedCode===d.c);if(!labels&&!selected)continue
 let [x,y]=project(...d.p),off=selected?y-28:y
 if(!selected&&(x<35||x>w-35||y<58||y>h-30||boxes.some(([a,b])=>Math.abs(x-a)<(compact?64:77)&&Math.abs(off-b)<(compact?32:36))))continue
 let dark=!wipe&&pal().indexOf(colour(value(d)))>=(theme===2?4:4)&&metric!==1;
 boxes.push([x,off]);if(selected)boxes.push([x,y]);label.insertAdjacentHTML('beforeend','<span class="pin '+(selected?'sel':dark?'onDark':'')+'" style="left:'+x+'px;top:'+y+'px">'+short(d)+'</span>')
 }
 }
 function paint(){
 ctx.clearRect(0,0,590,486)
 paths.forEach((p,i)=>{ctx.fillStyle=colour(value(D[i]));ctx.fill(p,'evenodd')})
 if(relief&&heightData&&!wipe){
 let img=ctx.getImageData(0,0,canvas.width,canvas.height),b=img.data
 for(let j=0;j<486;j++)for(let i=0;i<590;i++){
 let k=(j*590+i)*4;if(!heightData[k])continue
 let slope=lookup(i+1,j)-lookup(i-1,j)+lookup(i,j+1)-lookup(i,j-1)
 let light=1+Math.tanh(slope/45)*(tilt?.30:.135)
 for(let m=0;m<3;m++)for(let n=0;n<3;n++){let a=((j*3+m)*1770+i*3+n)*4;for(let z=0;z<3;z++)b[a+z]*=light}
 }
 ctx.putImageData(img,0,0)
 }
 ctx.lineJoin='round';ctx.strokeStyle='rgba(255,255,255,0.85)';ctx.lineWidth=1.05;paths.forEach(p=>ctx.stroke(p))
 const otherIndex=D.findIndex(d=>d.c===pairedCode)
 if(fn===20&&otherIndex>=0){ctx.strokeStyle='#fff';ctx.lineWidth=4;ctx.stroke(paths[otherIndex]);ctx.strokeStyle='#fa60ba';ctx.lineWidth=2.4;ctx.stroke(paths[otherIndex])}
 let p=paths[D.indexOf(district())];ctx.strokeStyle='#fff';ctx.lineWidth=4;ctx.stroke(p);ctx.strokeStyle='#ff933e';ctx.lineWidth=2.4;ctx.stroke(p)
 if(wipe){let g=other.getContext('2d');g.setTransform(3,0,0,3,0,0);g.clearRect(0,0,590,486);paths.forEach((p,i)=>{g.fillStyle=colour(value(D[i],ref));g.fill(p,'evenodd');g.strokeStyle=i===D.indexOf(district())?'#ff953a':'white';g.lineWidth=i===D.indexOf(district())?2.5:1;g.stroke(p)})}
 if(tex)tex.needsUpdate=true;draw()
 }
 function hit(e){
 let x=e.clientX-rect.left,y=e.clientY-rect.top
 if(renderer){ray.setFromCamera({x:x/rect.width*2-1,y:1-y/rect.height*2},camera);let m=ray.intersectObject(mesh)[0];if(!m)return;x=m.uv.x*590;y=(1-m.uv.y)*486}
 else{x=(x-ox)/s+295;y=(y-oy)/(s*1.14)+243}
 return D[mg.getImageData(Math.floor(x),Math.floor(y),1,1).data[0]-1]
 }
 let start,hover=$('.hoverRead'),hoverFrame
 function hoverAt(e){
  if(!hover||start||wipe||renderer||e.pointerType==='touch'||!rect)return
  let d=hit(e)
  if(!d||d===district()){hover.hidden=true;return}
  let x=e.clientX-rect.left,y=e.clientY-rect.top
  hover.innerHTML='<b>'+d.n+'</b><span>'+fmt(value(d),prec())+' '+unit()+'</span>'
  hover.hidden=false
  hover.style.left=Math.max(6,Math.min(rect.width-hover.offsetWidth-6,x+15))+'px'
  hover.style.top=Math.max(6,y-hover.offsetHeight-10)+'px'
 }
 el.onpointerleave=()=>{cancelAnimationFrame(hoverFrame);if(hover)hover.hidden=true}
 el.onpointerdown=e=>{if(hover)hover.hidden=true;el.setPointerCapture(e.pointerId);start=[e.clientX,e.clientY,dx,dy]}
 el.onpointermove=e=>{cancelAnimationFrame(hoverFrame);if(!start)hoverFrame=requestAnimationFrame(()=>hoverAt(e));if(start){dx=start[2]+e.clientX-start[0];dy=start[3]+e.clientY-start[1];draw()}}
 el.onpointerup=e=>{if(start&&Math.hypot(e.clientX-start[0],e.clientY-start[1])<5){let d=hit(e);if(d)choose(d.c)}start=null};el.onpointercancel=()=>start=null
 el.onwheel=e=>{e.preventDefault();magnify(e.deltaY<0?1.13:.88)}
 let obs=new ResizeObserver(draw);obs.observe(el)
 geoView={draw,paint,dispose(){cancelAnimationFrame(hoverFrame);obs.disconnect();[mesh,shadow].forEach(m=>{m?.geometry.dispose();m?.material.dispose()});tex?.dispose();renderer?.dispose();renderer?.forceContextLoss();geoView=null}}
 paint()
}
function magnify(n){zoom=Math.max(.65,Math.min(6,zoom*n));geoView.draw()}
function resetMap(){zoom=1;dx=dy=angle=0;geoView?.draw()}
