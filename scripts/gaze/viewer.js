"use strict";
// 등록된 시선 본·눈꺼풀과 GLB의 정식 역바인드 행렬을 사용한다. 외부 파일을 요청하지 않는다.
const $ = id => document.getElementById(id);
const all = selector => Array.from(document.querySelectorAll(selector));
const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
function decode(text) {
    if (Uint8Array.fromBase64) return Uint8Array.fromBase64(text);
    const raw = atob(text), buf = new Uint8Array(raw.length);
    for (let i = 0; i < buf.length; ++i) buf[i] = raw.charCodeAt(i);
    return buf;
}
const source = decode($("source").textContent.trim());
const bytes = new DataView(source.buffer), jsonSize = bytes.getUint32(12,true);
const doc = JSON.parse(new TextDecoder().decode(source.subarray(20,20+jsonSize)));
const meta = JSON.parse(new TextDecoder().decode(decode($("settings").textContent.trim())));
const binaryStart = 28+jsonSize;
const plan = meta.config, maximum = plan.limits_deg;
const canvas = $("scene");
const gl = canvas.getContext("webgl2",{alpha:true,antialias:true});
const types = {5120:Int8Array,5121:Uint8Array,5122:Int16Array,5123:Uint16Array,5125:Uint32Array,5126:Float32Array};
const size = {SCALAR:1,VEC2:2,VEC3:3,VEC4:4};
const radians = Math.PI/180;
const initial = () => ({...Object.fromEntries(Object.keys(meta.poses).map(k=>[k,0])),x:0,y:0,blink:0,smile:0,open:0,yaw:0,pitch:0,frame:0,parts:"base",ortho:true,zoom:1,mouthRest:false,side:meta.facial?1:0});
const facial = meta.facial;
const channels = ["x","y","shutL","shutR","innerL","tailL","innerR","tailR",...(facial?.order||[])];
const state = initial(), materials = new Map(), cache = new Map();
let render, start = null;
const parts = [];
function read(index) {
    if (cache.has(index)) return cache.get(index);
    const a = doc.accessors[index], T = types[a.componentType], width = size[a.type];
    function array(v, type, offset, count) {
        const b = doc.bufferViews[v];
        return new types[type](source.buffer, binaryStart+(b.byteOffset||0)+(offset||0),count);
    }
    let data = new T(a.count*width);
    if (a.bufferView != null) {
        const view = doc.bufferViews[a.bufferView];
        const step = view.byteStride ? view.byteStride/T.BYTES_PER_ELEMENT : width;
        const src = array(a.bufferView,a.componentType,a.byteOffset,(a.count-1)*step+width);
        if (step===width) data = a.sparse ? src.slice() : src;
        else for (let i=0;i<a.count;i++) data.set(src.subarray(step*i,step*i+width),width*i);
    }
    if (a.sparse) {
        const s = a.sparse;
        const ids = array(s.indices.bufferView,s.indices.componentType,s.indices.byteOffset,s.count);
        const vals = array(s.values.bufferView,a.componentType,s.values.byteOffset,s.count*width);
        for (let i=0;i<ids.length;i++) data.set(vals.subarray(i*width,(i+1)*width),ids[i]*width);
    }
    cache.set(index,data);
    return data;
}
function program() {
    const vertex = `
    layout(location=0) in vec3 p;
    layout(location=1) in vec3 n;
    layout(location=2) in vec4 color;
    layout(location=3) in vec4 joint;
    layout(location=4) in vec4 weight;
    layout(location=5) in vec2 uv;
    uniform highp sampler2D skeleton;
    uniform vec3 center,pivot;
    uniform mat3 camera,turn;
    uniform vec2 zoom;
    uniform float distanceM;
    out vec3 normal;
    out vec4 rgba;
    out vec2 coords;
    vec4 row(int i){
        return texelFetch(skeleton,ivec2(i,int(joint.x)),0)*weight.x+
            texelFetch(skeleton,ivec2(i,int(joint.y)),0)*weight.y+
            texelFetch(skeleton,ivec2(i,int(joint.z)),0)*weight.z+
            texelFetch(skeleton,ivec2(i,int(joint.w)),0)*weight.w;
    }
    void main(){
        vec4 A=row(0),B=row(1),C=row(2),src=vec4(p,1.);
        vec3 pos=vec3(dot(A,src),dot(B,src),dot(C,src));
        vec3 q=camera*(pivot+turn*(pos-pivot)-center);
        float d=distanceM- q.z;
        if(distanceM>0.) {
            float f=distanceM*8.,b=distanceM*.01;
            gl_Position=vec4(q.xy*zoom*distanceM,((f+b)*d-2.*f*b)/(f-b),d);
        }else gl_Position=vec4(q.xy*zoom,-q.z/max(.001,16./zoom.y),1.);
        normal=camera*turn*vec3(dot(A.xyz,n),dot(B.xyz,n),dot(C.xyz,n));
        rgba=color;coords=uv;
    }`;
    const pixel = `
    in vec3 normal;
    in vec4 rgba;
    in vec2 coords;
    uniform sampler2D tex;
    uniform vec4 factor;
    uniform float cutoff;
    out vec4 pixel;
    vec3 srgb(vec3 c){return mix(c*12.92,1.055*pow(c,vec3(1./2.4))-.055,step(vec3(.0031308),c));}
    void main(){
        vec4 c=rgba*texture(tex,coords)*factor;
        if(c.a<cutoff) discard;
        float l=dot(normalize(normal),normalize(vec3(-.4,.63,.8)));
        pixel=vec4(srgb(max(vec3(0.),c.rgb*(.83+.18*smoothstep(-.4,.68,l)))),1.);
    }`;
    const prog=gl.createProgram();
    for (const [type,text] of [[gl.VERTEX_SHADER,vertex],[gl.FRAGMENT_SHADER,pixel]]) {
        const s=gl.createShader(type);
        gl.shaderSource(s,"#version 300 es\nprecision highp float;\n"+text);
        gl.compileShader(s);
        if(!gl.getShaderParameter(s,gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(s));
        gl.attachShader(prog,s);gl.deleteShader(s);
    }
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(prog));
    gl.useProgram(prog);
    const u={};
    for (const key of ["center","pivot","camera","turn","zoom","distanceM","skeleton","tex","factor","cutoff"]) {
        u[key]=gl.getUniformLocation(prog,key);
    }
    gl.uniform1i(u.skeleton,1);gl.uniform1i(u.tex,0);
    return u;
}
function texture() {
    const tex=gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D,tex);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.NEAREST);
    return tex;
}
async function diffuse(binding) {
    if(!binding) return null;
    if(materials.has(binding.index))return materials.get(binding.index);
    const ref=doc.textures[binding.index], img=doc.images[ref.source];
    const v=doc.bufferViews[img.bufferView], offset=binaryStart+(v.byteOffset||0);
    const data=await createImageBitmap(new Blob([source.subarray(offset,offset+v.byteLength)],{type:img.mimeType}),
        {colorSpaceConversion:"none",premultiplyAlpha:"none"});
    const tex=texture();
    gl.texImage2D(gl.TEXTURE_2D,0,gl.SRGB8_ALPHA8,gl.RGBA,gl.UNSIGNED_BYTE,data);
    gl.generateMipmap(gl.TEXTURE_2D);data.close();
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);
    materials.set(binding.index,tex);
    return tex;
}
function buffer(data, target=gl.ARRAY_BUFFER){
    const b=gl.createBuffer();gl.bindBuffer(target,b);gl.bufferData(target,data,gl.STATIC_DRAW);
    return b;
}
function attribute(slot,id){
    if(id==null)return null;
    const a=doc.accessors[id], data=read(id), gpu=buffer(data);
    gl.enableVertexAttribArray(slot);
    gl.vertexAttribPointer(slot,size[a.type],a.componentType,!!a.normalized,0,0);
    return {data,gpu};
}
function controls(piece){
    const d=meta.poses, byName=plan.lids[piece.name];
    const v=piece.weights.slice();
    for(const key of Object.keys(d)){
        if(state.mouthRest)continue;
        const target=d[key]?.[piece.id];
        if (target) target.forEach((t,i)=>{v[i]+=(t-piece.weights[i])*state[key]});
    }
    if(facial)for(const side of ["L","R"]){
        const group=facial.brows[side];
        if(piece.name!==group.part)continue;
        for(const [key,i,j] of group.mapping){
            const a=Math.max(0,1-group.steps*Math.abs(i-state["inner"+side]));
            const b=Math.max(0,1-group.steps*Math.abs(j-state["tail"+side]));
            v[piece.names.indexOf(key)]=a*b;
        }
    }
    if(byName)for(const [side,row] of Object.entries(byName)){
        const amount=facial?state["shut"+side]:state.blink;
        const phase=amount*row.blink.length;
        const fold=facial?.folds[side]?.[piece.name];
        // 입만 고정한 비교에서도 눈웃음은 원래 자세를 유지한다.
        if(fold)v[piece.names.indexOf(fold)]=state.smile*Math.max(0,phase-row.blink.length+1);
        row.blink.forEach((k,i)=>{v[piece.names.indexOf(k)]=Math.max(0,1-Math.abs(i+1-phase))});
        if(row.up!=null){
            const w=Math.max(0,1-phase);
            v[piece.names.indexOf(row.up)]=Math.max(0,state.y/maximum.up)*w;
            v[piece.names.indexOf(row.down)]=Math.max(0,-state.y/maximum.down)*w;
        }
    }
    return v;
}
function update(p) {
    if(!p.targets.length)return;
    const w=controls(p), key=w.join(",");
    if(key===p.active)return;
    for(const [stream,field] of [[p.xyz,"POSITION"],[p.normals,"NORMAL"]]){
        if(!stream)continue;
        const data=new Float32Array(stream.data);
        w.forEach((a,i)=>{
            const idx=p.targets[i]?.[field];
            if(!a || idx==null)return;
            const diff=read(idx);
            for(let j=0;j<data.length;j++)data[j]+=a*diff[j];
        });
        gl.bindBuffer(gl.ARRAY_BUFFER,stream.gpu);gl.bufferSubData(gl.ARRAY_BUFFER,0,data);
    }
    p.active=key;
}
function rotation(a,e){
    const s=Math.sin(a*radians),c=Math.cos(a*radians),v=Math.sin(e*radians),b=Math.cos(e*radians);
    return [c,-s*v,-s*b,0,b,-v,s,c*v,c*b];
}
function renderScene(u){
    const r=canvas.parentElement.getBoundingClientRect(), scale=Math.min(devicePixelRatio||1,2,2048/Math.max(r.width,r.height));
    const w=Math.max(1,Math.round(r.width*scale)),h=Math.max(1,Math.round(r.height*scale));
    if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h}
    gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
    const primary=eyePanels(canvas,state.side,meta.side_cameras,(rect,angle,focus,extent)=>{
        gl.viewport(...rect);
        gl.uniformMatrix3fv(u.camera,false,rotation(-angle,0));
        drawParts(u,focus,rect[2],rect[3],extent,1);
    });
    gl.viewport(...primary);
    drawMain(u,primary[2],primary[3]);
    gl.bindVertexArray(null);
    if(gl.getError()!==gl.NO_ERROR||gl.isContextLost())throw Error("3D 렌더링 실패");
}
function drawMain(u,w,h){
    gl.uniformMatrix3fv(u.camera,false,rotation(-state.yaw,-state.pitch));
    const n=state.parts==="eyes"&&![1,2].includes(state.frame)?1:state.frame, d=meta.distance;
    const center=(n===0?meta.face[0]:meta.center).slice();
    if(n===2){
        const side=state.yaw<0?"R":"L";
        [center[0],center[1]]=plan.eyes[side].iris_xz_m;
        center[2]=meta.pupils[plan.eyes[side].part][2];
    }
    if(n===3)center.splice(0,3,...meta.mouth.center);
    const extent=n===3?meta.mouth.span*Math.max(1.6,2.4*h/w):n===2?Math.max(d,d*1.55*h/w):n===1?Math.max(d*1.23,d*2.35*h/w):meta.face[1]*Math.max(1,h/w);
    drawParts(u,center,w,h,extent,state.zoom);
    const distance=state.ortho?0:Math.max(meta.distance*3,meta.camera_m);
    canvas.dataset.projection=state.ortho?"orthographic":"perspective";
    const vertical=state.ortho?0:2*Math.atan(extent/(2*state.zoom*distance))/radians;
    $("lens").textContent=state.ortho?"직교 · 조형 기준":
        "원근 보조 · "+distance.toFixed(3)+" m · 세로 "+vertical.toFixed(1)+"°";
}
function drawParts(u,center,w,h,extent,factor){
    gl.uniform3fv(u.center,center);
    gl.uniform1f(u.distanceM,state.ortho?0:Math.max(meta.distance*3,meta.camera_m));
    gl.uniform2f(u.zoom,2*h/w*factor/extent,2*factor/extent);
    for(const p of parts){
        if(state.parts==="eyes"&&!p.eye)continue;
        if(state.parts==="socket"&&!plan.skin.includes(p.name))continue;
        if(state.parts==="base"&&!meta.base.includes(p.name))continue;
        gl.bindVertexArray(p.vao);update(p);
        gl.activeTexture(gl.TEXTURE1);gl.bindTexture(gl.TEXTURE_2D,p.skin);
        gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,p.tex);
        gl.uniform4fv(u.factor,p.pbr.baseColorFactor||[1,1,1,1]);
        gl.uniform1f(u.cutoff,p.mat.alphaMode==="MASK"?(p.mat.alphaCutoff??.5):.01);
        gl.uniform3fv(u.pivot,p.eye||[0,0,0]);
        gl.uniformMatrix3fv(u.turn,false,p.eye?rotation(state.x,state.y):rotation(0,0));
        if(p.mat.doubleSided)gl.disable(gl.CULL_FACE);else gl.enable(gl.CULL_FACE);
        if(p.indices==null)gl.drawArrays(gl.TRIANGLES,0,p.count);
        else gl.drawElements(gl.TRIANGLES,p.count,p.indices,0);
    }
}
async function load(){
    if(!gl)throw Error("WebGL 2를 사용할 수 없습니다.");
    const u=program();
    gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LEQUAL);
    gl.vertexAttrib4f(2,1,1,1,1);
    gl.vertexAttrib4f(3,0,0,0,0);
    gl.vertexAttrib4f(4,1,0,0,0);
    const white=texture();
    gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,1,1,0,gl.RGBA,gl.UNSIGNED_BYTE,new Uint8Array([255,255,255,255]));
    const transforms=meta.matrices.map(encoded=>{
        const f=new Float32Array(decode(encoded).buffer),tex=texture();
        gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA32F,3,f.length/12,0,gl.RGBA,gl.FLOAT,f);
        return tex;
    });
    for(const [id,ref] of Object.entries(meta.nodes)){
        const node=doc.nodes[id],mesh=doc.meshes[node.mesh];
        for(const p of mesh.primitives){
            const mat=doc.materials?.[p.material]||{},pbr=mat.pbrMetallicRoughness||{};
            const tex=await diffuse(pbr.baseColorTexture)||white;
            const v=p.attributes,vao=gl.createVertexArray();gl.bindVertexArray(vao);
            const xyz=attribute(0,v.POSITION),normals=attribute(1,v.NORMAL);
            attribute(2,v.COLOR_0);attribute(3,v.JOINTS_0);attribute(4,v.WEIGHTS_0);
            attribute(5,v["TEXCOORD_"+(pbr.baseColorTexture?.texCoord||0)]);
            if(p.indices!=null)buffer(read(p.indices),gl.ELEMENT_ARRAY_BUFFER);
            const targets=p.targets||[];
            parts.push({id,name:ref.name,eye:meta.pupils[ref.name],mat,pbr,xyz,normals,tex,vao,
                count:doc.accessors[p.indices??v.POSITION].count,indices:doc.accessors[p.indices]?.componentType,
                names:mesh.extras?.targetNames||[],targets,skin:transforms[ref.matrices],
                weights:node.weights||mesh.weights||new Array(targets.length).fill(0)});
            gl.bindVertexArray(null);
        }
    }
    render=()=>renderScene(u);
    requestDraw();
}
let scheduled=false;
function requestDraw(){
    if(!scheduled&&render){scheduled=true;requestAnimationFrame(draw)}
}
function draw(time){
    scheduled=false;
    if(start!==null){
        // 버튼을 누른 프레임의 RAF 시각이 이벤트 시각보다 조금 이를 수 있다.
        const t=Math.max(0,time-start)/820,k=Math.floor(t),w=.5-.5*Math.cos(Math.PI*(t-k));
        if(k>=sequence.length-1){stop();setPose(sequence[0])}
        else{
            const a=sequence[k],b=sequence[k+1];
            setPose(a.map((v,i)=>v+(b[i]-v)*w));
            requestDraw();
        }
    }
    try{
        render();labels();document.body.dataset.state="ready"
    }catch(e){failure(e)}
}
function failure(e){
    $("error").textContent="표시를 중단했습니다. 상단 저장 버튼으로 GLB를 열어 보세요. "+e.message;
    document.body.dataset.state="failed";
    all("main button, main input").forEach(el=>el.disabled=true);
    render=null;
}
function stop(){start=null}
function button(parent,t,k,v,action){
    const el=document.createElement("button");el.textContent=t;el.dataset[k]=v;
    el.onclick=()=>{action();requestDraw()};$(parent).appendChild(el)
}
function press(el,b){el.setAttribute("aria-pressed",String(b))}
const left=-maximum.left,right=maximum.right,up=maximum.up,down=-maximum.down;
const timeline=[[0,0,0],[left,0,0],[right,0,0],[0,0,0],[0,up,0],[0,down,0],[0,0,0],
                [left,up,0],[left,up,1],[left,up,0],[right,down,0],[right,down,1],[0,0,0]];
const sequence = facial ? facial.sequence.map(k=>facial.presets[k].v) : timeline;
$("mouthZoom").hidden=!meta.mouth;
function setPose(v){
    if(!facial){ [state.x,state.y,state.blink]=v; return }
    channels.forEach((key,i)=>{state[key]=v[i]});
    state.blink=(state.shutL+state.shutR)/2;
}
setPose(sequence[0]);
function aim(x,y){stop();state.x=x;state.y=y;requestDraw()}
function labels(){
    const deg=v=>Number(v.toFixed(1))+"°";
    $("angle").textContent="카메라 "+deg(state.yaw)+" / "+deg(state.pitch);
    $("ortho").textContent=state.ortho?"원근 보기":"직교로 복귀";
    $("ortho").setAttribute("aria-pressed",String(!state.ortho));
    $("ortho").setAttribute("aria-label","원근 보조 보기");
    $("auto").textContent=start===null?"시선·감기 시험 재생":"시험 정지";
    for(const [key,label] of [["x","xx"],["y","yy"],["blink","bb"],["open","jaw"],["smile","lips"]]){
        if(!$(key))continue;
        $(key).value=state[key];
        $(label).textContent=key==="x"||key==="y"?deg(state[key]):Math.round(state[key]*100)+"%";
    }
    for(const key of (facial?channels.slice(2):Object.keys(meta.poses))){
        if($(key) && $(key+"Out")){
            $(key).value=state[key];$(key+"Out").textContent=Math.round(100*state[key])+"%";
        }
    }
    if(facial){
        const selected=Object.entries(facial.presets).find(([,p])=>p.v.every((v,i)=>Math.abs(v-state[channels[i]])<1e-6));
        const current=$("preset").value, lastPose=facial.presets[current];
        const match=lastPose?.v.every((v,i)=>Math.abs(v-state[channels[i]])<1e-6);
        const name=match?current:selected?.[0]||"manual";
        $("preset").value=name;
        const data=facial.presets[name];
        const partial=data?.missing.length?" · 미지원 "+data.missing.map(k=>mouthNames[k]).join(", "):"";
        $("poseGuide").textContent=(start!==null?"재생 중":(data?.comment||"직접 조작 · 지정 자세 밖의 조합도 시험할 수 있습니다."))+partial;
        if($("mouthRest")){
            press($("mouthRest"),state.mouthRest);
            $("mouthRest").textContent=state.mouthRest?"입 연동 복원":"입만 중립 고정";
        }
        $("auto").textContent=start===null?"표정·시선 시험 재생":"시험 정지";
    }
    for(const b of all("[data-wide]")){
        press(b,!state.mouthRest && state.open===1 && state.thrust===1 && state.corner===+b.dataset.wide &&
              Object.keys(meta.poses).every(k=>["open","corner","thrust"].includes(k)||!state[k]));
    }
    for(const key of ["frame","parts","yaw","aim","side"]){
        const value=key==="aim"?[state.x,state.y].join(","):String(state[key]);
        for(const e of all("[data-"+key+"]"))press(e,e.dataset[key]===value);
    }
}
for(const [i,title]of ["↖","↑","↗","←","중앙","→","↙","↓","↘"].entries()){
    const x=[left,0,right][i%3], y=[up,0,down][Math.floor(i/3)];
    button("directions",title,"aim",x+","+y,()=>aim(x,y));
}
for(const y of [-90,-60,-45,0,45,60,90]){
    button("cameras",y===0?"정면":y+"°","yaw",y,()=>{state.yaw=y;state.pitch=0});
}
const mouthNames={smile:"미소",open:"개구",press:"누르기",pucker:"오므림",corner:"당김",thrust:"턱 전진",cheek:"볼 올림"};
if(facial){
    document.body.classList.add("with-face");
    document.title=document.querySelector("h1").textContent=meta.name+" · 3D 표정과 시선";
    document.querySelector("aside h2").textContent="시선과 감기";
    const choice=document.createElement("select");
    choice.id="preset";choice.setAttribute("aria-label","표정 조합");choice.style.width="100%";
    choice.add(new Option("직접 조절","manual"));
    for(const [k,p] of Object.entries(facial.presets)){
        choice.add(new Option(p.label+(p.missing.length?" · 일부 키 없음":""),k));
    }
    choice.onchange=()=>{stop();if(facial.presets[choice.value])setPose(facial.presets[choice.value].v);requestDraw()};
    $("expressions").appendChild(choice);
    const labels={innerR:"우 안쪽",tailR:"우 꼬리",innerL:"좌 안쪽",tailL:"좌 꼬리",shutL:"좌 감기",shutR:"우 감기",
                  ...Object.fromEntries(facial.order.filter(k=>!["smile","open"].includes(k)).map(k=>[k,mouthNames[k]]))};
    const note=document.createElement("p");note.id="poseGuide";$("expressions").appendChild(note);
    if(facial.order.length){
        const actions=document.createElement("div");actions.id="faceActions";
        $("expressions").appendChild(actions);
        button("faceActions","입만 중립 고정","mode","rest",()=>{state.mouthRest=!state.mouthRest});
        actions.firstElementChild.id="mouthRest";
    }
    const hint=document.createElement("p");
    hint.textContent="눈썹과 개별 감기는 인물 기준 좌우입니다. 일부 키가 없으면 지원하는 요소만 적용합니다.";
    $("expressions").appendChild(hint);
    for(const [key,text] of Object.entries(labels))if(channels.includes(key))addMeter(key,text);
}else{
    for(const key of Object.keys(meta.poses))if(!["open","smile"].includes(key))addMeter(key,mouthNames[key]);
}
function addMeter(key,text){
    const row=document.createElement("label"),slider=document.createElement("input"),out=document.createElement("output");
    row.className="meter";row.textContent=text;slider.id=key;slider.type="range";slider.max=1;
    slider.min=key.startsWith("inner")||key.startsWith("tail")?-1:0;slider.step=.01;out.id=key+"Out";
    row.append(slider,out);$("expressions").appendChild(row)
}
for(const [key,label,ref]of [["smile","미소","lips"],["open","개구","jaw"]]){
    if(!meta.poses[key])continue;
    const el=document.createElement("label");el.className="meter";el.textContent=label;
    const slider=document.createElement("input"),txt=document.createElement("output");
    slider.id=key;slider.type="range";slider.min=0;slider.max=1;slider.step=.01;
    txt.id=ref;el.append(slider,txt);$("expressions").appendChild(el)
}
if(["open","corner","thrust"].every(k=>meta.poses[k])){
    document.body.classList.add("with-face");
    const guide=document.createElement("p"),group=document.createElement("div");
    guide.textContent="개구·턱 전진 100%에서 입꼬리 당김만 비교합니다.";
    group.id="wide";group.className="mini";group.style.marginTop="6px";
    $("expressions").append(guide,group);
    for(const t of [0,.5,1])button("wide","당김 "+100*t+"%","wide",t,()=>{
        stop();
        for(const role of Object.keys(meta.poses))state[role]=0;
        Object.assign(state,{open:1,thrust:1,corner:t,mouthRest:false});
    });
}
if($("expressions").children.length)$("expressions").appendChild(document.createElement("hr"));
Object.assign($("x"),{min:left,max:right});Object.assign($("y"),{min:down,max:up});
for(const e of all("input"))e.oninput=()=>{
    stop();state[e.id]=Number(e.value);
    if(facial){
        if(e.id==="blink")state.shutL=state.shutR=state.blink;
        state.blink=(state.shutL+state.shutR)/2;
    }
    requestDraw()
};
for(const key of ["parts","frame","side"])for(const b of all("[data-"+key+"]")){
    b.onclick=()=>{
        state[key]=key==="parts"?b.dataset.parts:Number(b.dataset[key]);
        if(key!=="side")state.zoom=1;
        requestDraw()
    }
}
$("auto").onclick=()=>{if(start===null)start=performance.now();else stop();requestDraw()};
$("ortho").onclick=()=>{state.ortho=!state.ortho;requestDraw()};
$("reset").onclick=()=>{stop();Object.assign(state,initial());setPose(sequence[0]);requestDraw()};
function zoom(factor){state.zoom=clamp(state.zoom*factor,.48,4);requestDraw()}
$("closer").onclick=()=>zoom(1.25);$("farther").onclick=()=>zoom(.8);
$("hash").textContent="GLB　"+meta.asset.slice(0,12);
$("save").onclick=()=>{
    const a=document.createElement("a");a.download=meta.name+".glb";
    a.href=URL.createObjectURL(new Blob([source],{type:"model/gltf-binary"}));
    a.click();setTimeout(()=>URL.revokeObjectURL(a.href),10000)
};
let last=null;
canvas.onpointerdown=e=>{last=[e.clientX,e.clientY];canvas.setPointerCapture(e.pointerId)};
canvas.onpointermove=e=>{
    if(!last||!canvas.hasPointerCapture(e.pointerId))return;
    state.yaw=((state.yaw-(e.clientX-last[0])*.4)%360+540)%360-180;
    state.pitch=clamp(state.pitch+(e.clientY-last[1])*.35,-85,85);
    last=[e.clientX,e.clientY];requestDraw()
};
canvas.onpointerup=canvas.onpointercancel=canvas.onlostpointercapture=()=>{last=null};
canvas.addEventListener("wheel",e=>{e.preventDefault();zoom(Math.exp(-clamp(e.deltaY,-220,220)*.0013))},{passive:false});
document.addEventListener("keydown",e=>{
    if(["INPUT","SELECT"].includes(e.target.tagName))return;
    const v={ArrowLeft:[left,0],ArrowRight:[right,0],ArrowUp:[0,up],ArrowDown:[0,down],Home:[0,0]}[e.key];
    if(v){e.preventDefault();aim(...v)}
});
new ResizeObserver(requestDraw).observe(canvas);
load().catch(failure);
