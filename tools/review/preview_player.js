const fine={on:false}, indices=new Map(), labels=new Map();
let demo=null, bank=null, dragging=null;
function guidedCamera(){}
function paintSection(){}
function updateLabels(){
  $("frame").value=Math.round(state.frame);
  $("time").textContent=Math.round(state.frame)+" / "+state.frames+" f";
  $("title").textContent=(hand.active?handTitle():labels.get(state.name))+"  ·  "+Math.round(state.yaw%360)+"°";
}
function applyDemo(nodes){
  const row=demo.frames[Math.round(state.frame)];
  const root=nodes[meta.bones.Root];
  const offset=multiply(matrix(root),matrix({translation:row.slice(0,3)}));
  root.translation=Array.from(offset.slice(12,15));
  demo.bones.forEach((name,i)=>{
    const node=nodes[indices.get(name)];
    if(!node)throw Error("시범 본 누락 "+name);
    node.rotation=product(node.rotation||[0,0,0,1],row.slice(3+i*4,7+i*4));
  });
}
function syncPlayer(){
  syncHandControls();
  $("play").textContent=state.playing?"일시정지":"재생";
  $("frame").max=state.frames;
  for(const el of all("[data-mode]"))el.setAttribute("aria-pressed",el.dataset.mode===state.mode);
  for(const el of all("[data-clip]"))el.setAttribute("aria-pressed",el.dataset.clip===state.name);
  for(const k of ["orbit","bones","clay","portrait"])$(k).setAttribute("aria-pressed",state[k]);
  draw();
}
function pickClip(name,playing=true){
  leaveHand();
  demo=bank?.[name]||null;
  state.name=name;state.start=0;state.frame=0;state.playing=playing;
  if(demo)state.frames=demo.frames.length-1;
  else if(name==="") {channels=[];state.frames=0;state.playing=false;}
  else prepareClip(name);
  syncPlayer();
}
function seekFrame(v){
  state.playing=false;
  state.frame=clamp(v,0,state.frames);
  syncPlayer();
}
function tick(t){
  const dt=Math.min(.12,(t-last)*.001);last=t;
  if(state.playing&&state.frames)state.frame=(state.frame+24*dt*Number($("rate").value))%state.frames;
  if(state.orbit)state.yaw=(state.yaw+dt*32)%360;
  if(state.playing||state.orbit)draw();
  requestAnimationFrame(tick);
}
async function startPlayer(){
  const data=$("poses").textContent.trim();
  if(data){
    const raw=new Blob([decode(data)]).stream().pipeThrough(new DecompressionStream("gzip"));
    bank=JSON.parse(await new Response(raw).text());
    $("poses").textContent="";
  }
  doc.nodes.forEach((node,i)=>indices.set(node.name,i));
  $("kind").textContent=bank?"공용 리그 동작 시범":"GLB 저장 동작";
  $("note").textContent=bank?"이 모델의 뼈와 발 높이로 계산한 열람용 동작입니다. 다운로드 파일에는 저장되지 않습니다. 깊은 굽힘과 착장 간섭은 별도 확인이 필요합니다.":"교환 파일에 포함된 클립을 재생합니다.";
  const known={Walk:"걷기",Run:"달리기",SitStand:"앉았다 일어나기",Jump:"두 발 점프",Shuffle:"셔플",Yoga:"요가",Hello:"도약 인사"};
  const names=bank?Object.keys(bank):meta.native;
  for(const key of [...names,""]){
    const b=document.createElement("button");
    b.textContent=key?(bank?.[key]?.label||known[key]||key):"중립 자세";
    labels.set(key,b.textContent);
    b.dataset.clip=key;b.onclick=()=>pickClip(key);
    $("clips").append(b);
  }
  $("play").onclick=()=>{if(!state.frames)pickClip(names[0]);else{state.playing=!state.playing;syncPlayer();}};
  $("frame").oninput=e=>seekFrame(+e.target.value);
  $("prev").onclick=()=>seekFrame(Math.round(state.frame)-1);
  $("next").onclick=()=>seekFrame(Math.round(state.frame)+1);
  for(const el of all("[data-mode]"))el.onclick=()=>{state.mode=el.dataset.mode;syncPlayer();};
  for(const el of all("[data-view]"))el.onclick=()=>{state.yaw=+el.dataset.view;state.pitch=0;state.orbit=false;syncPlayer();};
  for(const k of ["orbit","bones","clay","portrait"])$(k).onclick=()=>{
    state[k]=!state[k];if(k==="portrait")state.scale=1;syncPlayer();
  };
  $("reset").onclick=()=>{
    Object.assign(state,{mode:"worn",yaw:0,pitch:0,scale:1,orbit:false,bones:false,clay:false,portrait:false});
    $("rate").value=1;seekFrame(0);
  };
  canvas.onpointerdown=e=>{dragging=[e.clientX,e.clientY];canvas.setPointerCapture(e.pointerId);};
  canvas.onlostpointercapture=()=>dragging=null;
  canvas.onpointermove=e=>{
    if(!dragging)return;
    state.yaw-=(e.clientX-dragging[0])*.5;state.pitch=clamp(state.pitch+(e.clientY-dragging[1])*.38,-80,80);
    dragging=[e.clientX,e.clientY];draw();
  };
  canvas.onwheel=e=>{e.preventDefault();state.scale=clamp(state.scale*Math.exp(-e.deltaY*.001),.5,4);draw();};
  document.onkeydown=e=>{
    if(e.target.matches("input,select,button"))return;
    const button={Space:"play",ArrowLeft:"prev",ArrowRight:"next"}[e.code];
    if(button){e.preventDefault();$(button).click();}
  };
  await setupHands();
  new ResizeObserver(draw).observe(canvas);
  pickClip(names.includes(location.hash.slice(1))?location.hash.slice(1):names[0]);
  if(location.hash==="#hands"&&hand.data)enterHand();
  if(location.hash==="#grip"&&hand.data&&Object.keys(hand.data.objects||{}).length)enterHand(true);
  window.ready=true;
  requestAnimationFrame(tick);
}
init().catch(e=>{$("error").textContent=e.message;console.error(e);});
