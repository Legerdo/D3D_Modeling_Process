// 손 검토는 실제 GLB를 휴식 상태에서 구동한다. 동작 전환 시 위치 버퍼를 원본으로 복구한다.
const hand={active:false,side:"l",key:"Fist",data:null,edited:null};
const palm=()=>hand.data.sides[hand.side];
// 손 옆에 있는 치마·가방은 반경 안에 있어도 손을 덮는다. 소체와 시험 피부만 남긴다.
function showPiece(piece,view){
  return hand.active?(piece.base||piece===palm().piece):piece[view];
}
const gesture=()=>palm().clips[hand.key];
const poseIndex=()=>Math.max(0,Math.min(24,Math.round(30-Math.abs(30-state.frame))));
function handTitle(){
  return (basket()?"양손":hand.side==="l"?"왼손":"오른손")+" · "+hand.data.titles[hand.key];
}
function handPixels(w,h){
  if(gesture().prop)return Math.min(w,h)*state.scale/(basket()?.405:hand.key==="Pen"?.34:.305);
  return Math.min(w,h)*state.scale/(palm().width*(hand.key==="Open"||hand.key==="Victory"?3.48:2.95));
}
function handCenter(){
  if(basket())return objectOrigin();
  const {center,basis,width}=palm();
  const below=hand.key==="Fist"||hand.key==="Thumb"?.42:.15;
  const point=center.map((v,i)=>v+width*(-below*basis[3*i+1]+.34*basis[3*i+2]));
  if(gesture().prop&&hand.key!=="Guard")return point.map((v,i)=>v*.6+objectOrigin()[i]*.4);
  return point;
}
function compose3(a,b){
  return Array.from({length:9},(_,i)=>{
    const r=i%3,c=i-r;
    return a[r]*b[c]+a[3+r]*b[c+1]+a[6+r]*b[c+2];
  });
}
function handCamera(){
  const sign=hand.side==="l"?1:-1;
  if(basket())return compose3(rotation(-state.yaw,state.pitch),
    compose3([0,-sign,0,0,0,1,-sign,0,0],palm().basis));
  const roll=["Thumb","Cup","Rod"].includes(hand.key)?-sign*Math.PI/2:0;
  const a=Math.cos(roll),b=Math.sin(roll);
  return compose3([a,b,0,-b,a,0,0,0,1],compose3(rotation(-state.yaw,state.pitch),palm().basis));
}
function applyHand(nodes){
  const row=gesture().frames[poseIndex()];
  palm().bones.forEach((name,i)=>{
    const node=nodes[indices.get(name)];
    node.rotation=product(node.rotation||[0,0,0,1],row.slice(i*4,i*4+4));
  });
}
function syncSkin(){
  gl.uniform1f(uniform.handRadius,hand.active?palm().width*1.98:0);
  if(hand.edited){
    const p=hand.edited;
    gl.bindBuffer(gl.ARRAY_BUFFER,p.xyz.gpu);
    gl.bufferSubData(gl.ARRAY_BUFFER,0,p.xyz.out||p.xyz.data);
    hand.edited=null;
  }
  if(!hand.active||!gesture().ids.length)return;
  const p=palm().piece;
  const points=(p.xyz.out||p.xyz.data).slice(),delta=gesture().offsets[poseIndex()];
  gesture().ids.forEach((id,k)=>{
    for(let j=0;j<3;j++)points[3*id+j]+=delta[3*k+j];
  });
  gl.bindBuffer(gl.ARRAY_BUFFER,p.xyz.gpu);
  gl.bufferSubData(gl.ARRAY_BUFFER,0,points);
  hand.edited=p;
}
function fingerBones(project){
  const dot=p=>{ctx.beginPath();ctx.arc(...p,3.7,0,2*Math.PI);ctx.fillStyle="#09a689";ctx.fill();ctx.strokeStyle="#fff";ctx.lineWidth=1;ctx.stroke()};
  const at=k=>project(matrices[indices.get(k)].slice(12,15));
  const wrist=at("hand_"+hand.side);
  for(let i=0;i<15;i+=3){
    const chain=palm().bones.slice(i,i+3).map(at);
    ctx.beginPath();ctx.moveTo(...wrist);chain.forEach(q=>ctx.lineTo(...q));
    ctx.strokeStyle="#fff";ctx.lineWidth=4;ctx.stroke();
    ctx.strokeStyle="#135951";ctx.lineWidth=1.8;ctx.stroke();
    chain.forEach(dot);
  }
  dot(wrist);
}
function syncHandControls(){
  if(!hand.data)return;
  $("bodyTab").setAttribute("aria-pressed",!hand.active);
  const grip=hand.active&&!!gesture().prop;
  $("handTab").setAttribute("aria-pressed",hand.active&&!grip);
  $("gripTab").setAttribute("aria-pressed",grip);
  $("gripTab").hidden=!Object.keys(hand.data.objects||{}).length;
  for(const k of ["layers","portrait","clips"])$(k).hidden=hand.active;
  for(const k of ["gestures","sides"])$(k).hidden=!hand.active;
  if(basket())$("sides").hidden=true;
  for(const k of ["props","contact"])$(k).hidden=!grip;
  for(const el of all("[data-gesture]"))el.hidden=!!palm().clips[el.dataset.gesture].prop!==grip;
  for(const el of all("[data-gesture]"))el.setAttribute("aria-pressed",el.dataset.gesture===hand.key);
  for(const el of all("[data-hand]"))el.setAttribute("aria-pressed",el.dataset.hand===hand.side);
  const views=all("[data-view],[data-angle]");
  views[0].textContent=hand.active?"손바닥":"정면";
  views[4].textContent=hand.active?"손등":"뒤";
  $("kind").textContent=hand.active?"손가락 · 양손 개별 시범":hand.kind;
  const held=hand.data.held?.length?" · 보류 "+hand.data.held.join(", "):"";
  $("note").textContent=hand.active?"소체에서 손을 확인합니다. 재생하면 중립으로 돌아옵니다. 주름 보정은 이 화면에만 적용됩니다."+held:hand.note;
  if(grip)gripText();
}
function chooseGesture(key){
  hand.key=key;
  const sign=hand.side==="l"?1:-1;
  Object.assign(state,{name:"",start:0,frames:60,frame:24,playing:false,mode:"worn",
    scale:1,portrait:false,orbit:false,pitch:key==="Thumb"?-22:0,
    yaw:key==="Pinch"?sign*65:key==="Fist"?-sign*24:0});
  if(gesture().prop){
    hand.hidden=false;
    state.yaw=sign*({Ball:61,Basket:12,Cup:-28,Rod:-23,Guard:42,Card:38,Pen:38}[key]);
    state.pitch=basket()?8:key==="Cup"?-16:12;
  }
  syncPlayer();
}
function enterHand(grip=false){
  if(!hand.active){
    if(hand.before)hand.before();
    hand.previous=state.name;
  }
  hand.active=true;
  chooseGesture(Object.keys(palm().clips).find(k=>!!palm().clips[k].prop===grip));
}
function leaveHand(){
  if(hand.active)Object.assign(state,{scale:1,yaw:-31,pitch:4,orbit:false,bones:false});
  hand.active=false;
}
async function setupHands(){
  const raw=$("hands").textContent.trim();
  if(!raw)return;
  const stream=new Blob([decode(raw)]).stream().pipeThrough(new DecompressionStream("gzip"));
  hand.data=JSON.parse(await new Response(stream).text());
  if(!hand.data.titles[hand.key])hand.key=Object.keys(hand.data.titles)[0];
  $("hands").textContent="";
  if(hand.data.asset!==meta.asset)throw Error("손 점검 파일과 교환본이 다릅니다.");
  for(const side of Object.values(hand.data.sides)){
    side.piece=parts.filter(p=>p.name===side.part)[side.primitive];
    if(!side.piece||side.bones.some(k=>!indices.has(k)))throw Error("손 부품과 마디의 대응이 없습니다.");
  }
  hand.kind=$("kind").textContent;hand.note=$("note").textContent;
  $("tabs").hidden=false;
  $("handTab").onclick=()=>enterHand();
  $("gripTab").onclick=()=>enterHand(true);
  $("objectToggle").onclick=()=>{hand.hidden=!hand.hidden;syncPlayer();};
  $("bodyTab").onclick=()=>{if(hand.active)pickClip(hand.previous,false);};
  for(const [key,label] of Object.entries(hand.data.titles)){
    const b=document.createElement("button");
    b.textContent=label;b.dataset.gesture=key;b.onclick=()=>chooseGesture(key);
    $("gestures").append(b);
  }
  for(const el of all("[data-hand]"))el.onclick=()=>{hand.side=el.dataset.hand;chooseGesture(hand.key);};
}
