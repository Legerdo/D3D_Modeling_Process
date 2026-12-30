"use strict";
// 전체 GLB를 그대로 푼다. 파일 URL에서도 서버, 외부 모듈과 인터넷 연결이 필요하지 않다.
const $ = id => document.getElementById(id);
const all = s => Array.from(document.querySelectorAll(s));
const clamp = (v,a,b) => Math.max(a,Math.min(b,v));
const meta = JSON.parse($("settings").textContent);
const canvas = $("scene"), gl = canvas.getContext("webgl2",{alpha:true, antialias:true,powerPreference:"high-performance"});
const ctx=$("guide").getContext("2d"), ground=$("shadow").getContext("2d");
const radians=Math.PI/180, materials=new Map(), cache=new Map(), parts=[];
const types={5120:Int8Array,5121:Uint8Array,5122:Int16Array,5123:Uint16Array,5125:Uint32Array,5126:Float32Array};
const size={SCALAR:1,VEC2:2,VEC3:3,VEC4:4,MAT4:16};
let doc, source, binaryStart, uniform, rigTexture, channels, matrices, vertexPose;
const state={perspective:false,mode:"worn",name:"Walk",yaw:-31,pitch:4,scale:1,pan:[0,0],bones:false,clay:false,frame:0,playing:false,portrait:false,segment:null,axis:-1,deg:0,orbit:false};
let delta=0,last=0,scheduled=false;
const btnPlay='<svg viewBox="0 0 24 24"><path d="M7 4 21 12 7 20Z" fill="currentColor"/></svg>';
const btnPause='<svg viewBox="0 0 24 24"><path fill="currentColor" d="M6 5h4v14H6zm9 0h4v14h-4z"/></svg>';
// @shared
function multiply(a,b){
    const m=new Float64Array(16);
    for(let i=0;i<16;i+=4)for(let j=0;j<4;j++)
        m[i+j]=a[j]*b[i]+a[4+j]*b[i+1]+a[8+j]*b[i+2]+a[12+j]*b[i+3];
    return m;
}
function matrix(n){
    if(n.matrix)return n.matrix;
    const [x,y,z,w]=n.rotation||[0,0,0,1], [a,b,c]=n.scale||[1,1,1];
    return [a*(1-2*(y*y+z*z)),a*2*(x*y+w*z),a*2*(x*z-w*y),0,
            b*2*(x*y-w*z),b*(1-2*(x*x+z*z)),b*2*(y*z+w*x),0,
            c*2*(x*z+w*y),c*2*(y*z-w*x),c*(1-2*(x*x+y*y)),0,...(n.translation||[0,0,0]),1];
}
function evaluate(ch,t){
    const {input,values,num,mode,path}=ch;
    let lo=0,hi=input.length-1;
    if(t>=input[hi])lo=hi;
    else while(hi-lo>1){const mid=lo+hi>>1;if(input[mid]<=t)lo=mid;else hi=mid;}
    const a=values.subarray(lo*num,(lo+1)*num);
    if(lo===hi||mode==="STEP"||t<=input[lo])return a;
    if(mode!=="LINEAR")throw Error("지원하지 않는 보간 "+mode);
    const f=(t-input[lo])/(input[hi]-input[lo]);
    let g=1-f,h=f;
    const b=values.subarray(hi*num,(hi+1)*num);
    if(path==="rotation"){
        let d=a[0]*b[0]+a[1]*b[1]+a[2]*b[2]+a[3]*b[3];
        const sign=d<0?-1:1;
        if(Math.abs(d)<.999999){
            const r=Math.acos(Math.abs(d)),inv=1/Math.sin(r);
            g=Math.sin(r*(1-f))*inv;
            h=Math.sin(r*f)*inv;
        }
        h*=sign;
    }
    const q=Array.from(a,(x,i)=>x*g+b[i]*h);
    if(path==="rotation"){const n=Math.hypot(...q);return q.map(x=>x/n);}
    return q;
}
function prepareClip(name){
    const anim=doc.animations.find(a=>a.name===name);
    if(!anim)throw Error(name+" 동작이 없습니다.");
    channels=anim.channels.map(c=>{
        const s=anim.samplers[c.sampler],input=read(s.input),values=read(s.output);
        return {idx:c.target.node,path:c.target.path,mode:s.interpolation||"LINEAR",
            input,values,num:values.length/input.length};
    });
    const lo=Math.min(...channels.map(c=>c.input[0]));
    const hi=Math.max(...channels.map(c=>c.input[c.input.length-1]));
    state.frames=Math.round((hi-lo)*24);
    state.start=lo;
}
function product(a,b){
    const [x,y,z,w]=a,[r,s,t,u]=b;
    return [w*r+x*u+y*t-z*s,w*s+y*u+z*r-x*t,w*t+z*u+x*s-y*r,w*u-x*r-y*s-z*t];
}
function singleAxis(nodes){
    const entry=meta.axes[state.axis],node=nodes[entry.node];
    const h=state.deg*radians*.5;
    node.rotation=product(node.rotation||[0,0,0,1],[...entry.axis.map(x=>x*Math.sin(h)),Math.cos(h)]);
}
function nextPose(frame){
    return meta.yoga.find(o=>frame+1>=o.start && frame+1<o.end)||meta.yoga.at(-1);
}
function axisSlider(index,value=0){
    const axis=meta.axes[index];
    state.axis=index;state.segment=null;state.autoPortrait=false;
    if(!axis){choose(state.name);return;}
    if(state.portrait&&!["neck_01","head"].includes(axis.bone))state.portrait=false;
    state.playing=false;state.deg=clamp(value,...axis.range);
    const f=$("degrees");
    f.min=axis.range[0];f.max=axis.range[1];f.value=state.deg;
    $("degree").textContent=Number(state.deg.toFixed(2))+"°";
    $("axis").value=String(index);
    $("angles").replaceChildren();
    for(const n of axis.samples){
        const b=document.createElement("button");
        b.textContent=Number(n.toFixed(2))+"°";
        b.setAttribute("aria-pressed",String(state.deg===n));
        b.onclick=()=>axisSlider(index,n);
        $("angles").appendChild(b);
    }
    $("hint").textContent="정지한 기준 자세에서 "+axis.label+"만 돌리는 검사입니다.";
    $("events").replaceChildren();
    sync();repaint();
}
let circling=0,angleT=0;
const fine={on:false,active:false,pose:"neutral",saved:null,dir:1,request:0,stamp:0,carry:0};
// @face-curves
function fineLabel(){
    syncForm();
    const name=faceNames[fine.pose];
    const signed=(state.yaw>0?"+":"")+state.yaw.toFixed(1)+"°";
    $("fineRead").textContent=signed;
    $("fineRange").value=state.yaw;
    $("fineRange").style.setProperty("--pos",((state.yaw+90)*100/180)+"%");
    $("facePitch").textContent=(-state.pitch).toFixed(1)+"°";
    $("groundStatus").textContent=signed;
    $("clipTitle").textContent=name;
    $("scene").dataset.pose=JSON.stringify(["face",state.yaw,fine.pose,state.pitch]);
    $("sweep").setAttribute("aria-pressed",String(fine.active));
    $("sweep").textContent=fine.active?"멈춤":"왕복 재생";
    for(const b of all("[data-face-pose]"))b.setAttribute("aria-pressed",String(b.dataset.facePose===fine.pose));
    for(const b of all("[data-face-angle]"))b.setAttribute("aria-pressed",String(state.yaw===Number(b.dataset.faceAngle)));
}
function stopSweep(){
    fine.active=false;cancelAnimationFrame(fine.request);fine.stamp=0;fine.carry=0;
    if(fine.on)fineLabel();
}
function fineAngle(value,resetPitch=false){
    stopSweep();
    state.yaw=clamp(Math.round(value*2)/2,-90,90);
    if(resetPitch)state.pitch=0;
    sync();repaint();
}
function faceReset(){
    Object.assign(state,{yaw:39,pitch:0,scale:1.57,pan:[0,0],portrait:true,autoPortrait:false});
    fineAngle(39);
}
function faceMode(enable,angle=39,expression="neutral",view="worn"){
    stopPoses();stopSweep();posing.visible=false;posing.area="cheek";
    if(enable){
        if(!meta.faceStates)throw Error("얼굴 표정 데이터가 없습니다.");
        if(!fine.on)fine.saved={...state,pan:state.pan.slice(),playing:false,orbit:false};
        turn(false);
        if(raf!=null)cancelAnimationFrame(raf);
        state.playing=false;state.axis=-1;state.bones=false;state.guide=false;
        state.mode=["worn","base","both"].includes(view)?view:"worn";
        fine.pose=Object.hasOwn(faceNames,expression)?expression:"neutral";
        fine.on=true;
        faceReset();
        state.yaw=clamp(Math.round(angle*2)/2,-90,90);
    }else{
        if(!fine.on)return;
        fine.on=false;$("guide").dataset.section="off";delete $("guide").dataset.facePose;
        Object.assign(state,fine.saved);fine.saved=null;
    }
    document.body.classList.toggle("fine",fine.on);
    document.querySelector('aside').scrollTop=0;
    if(enable&&innerWidth<=820)window.scrollTo(0,0);
    $("focusFace").setAttribute("aria-pressed",String(fine.on));
    sync();repaint();
}
function interval(){
    const v=$("fineBounds").value;
    return v==="left"?[30,60]:v==="right"?[-60,-30]:v==="both"?[-60,60]:[-90,90];
}
function faceTick(t){
    if(!fine.on||!fine.active)return;
    const [a,b]=interval();
    if(fine.stamp)fine.carry+=Math.min(175,t-fine.stamp)*Number($("fineRate").value)/1000;
    fine.stamp=t;
    if(fine.carry>=.5){
        let next=state.yaw+fine.dir*.5;
        if(next<a||next>b){fine.dir*=-1;next=state.yaw+fine.dir*.5;}
        state.yaw=clamp(next,a,b);
        fine.carry=Math.min(.5,fine.carry-.5);sync();repaint();
    }
    fine.request=requestAnimationFrame(faceTick);
}
function faceStart(){
    stopPoses();
    if(fine.active){stopSweep();return}
    const [a,b]=interval();
    if(state.yaw<a||state.yaw>b)fineAngle(a,true);
    fine.dir=state.yaw===b?-1:1;fine.active=true;fineLabel();
    fine.request=requestAnimationFrame(faceTick);
}
function fineControls(){
    installForm();
    $("focusFace").hidden=!meta.faceStates;
    $("focusFace").onclick=()=>faceMode(true);
    const close=()=>{
        if(location.hash.startsWith("#face/"))history.replaceState(null,"","#"+state.name);
        faceMode(false);
    };
    $("exitFine").onclick=close;
    $("fineLeft").onclick=()=>fineAngle(state.yaw-.5);
    $("fineRight").onclick=()=>fineAngle(state.yaw+.5);
    $("fineRange").oninput=e=>fineAngle(Number(e.target.value));
    $("sweep").onclick=faceStart;
    $("fineBounds").onchange=()=>{
        const go=fine.active;
        const [a,b]=interval();
        fineAngle(clamp(state.yaw,a,b),true);
        if(go)faceStart();
    };
    for(const b of all("[data-face-angle]"))b.onclick=()=>fineAngle(Number(b.dataset.faceAngle),true);
    for(const b of all("[data-face-pose]"))b.onclick=()=>choosePose(b.dataset.facePose);
    document.addEventListener("visibilitychange",()=>{if(document.hidden){stopSweep();stopPoses()}});
    document.addEventListener("keydown",e=>{
        if(!fine.on||e.altKey||e.ctrlKey||e.metaKey)return;
        if(e.code==="Escape"){e.preventDefault();close();return}
        if(e.target.closest("input,select,a"))return;
        const action={BracketLeft:()=>shiftPose(-1),BracketRight:()=>shiftPose(1),Space:faceStart,ArrowLeft:()=>$("fineLeft").click(),ArrowRight:()=>$("fineRight").click(),KeyR:faceReset}[e.code];
        if(action){e.preventDefault();action()}
    });
}

function spin(t){
    if(!state.orbit)return;
    if(angleT)state.yaw=(state.yaw+Math.min(240,t-angleT)*.026)%360;
    angleT=t;sync();repaint();
    circling=requestAnimationFrame(spin);
}
function turn(yes){
    if(circling)cancelAnimationFrame(circling);
    state.orbit=yes;angleT=0;
    if(yes){state.guide=false;circling=requestAnimationFrame(spin);}
    sync();repaint();
}
function guidedCamera(){
    if(!state.guide||state.axis>=0||state.name!=="Yoga")return;
    const now=state.frame+1;
    // 양쪽을 한 화면에서 대조하는 동작은 동일 각도를 유지한다. 각도 전환은 복귀 전후에만 둔다.
    const sections=meta.yoga;
    const angles=[90,90,0,0,0,0,0,0,40,0,0,26,26,72,72,37,37,21,21,78,35];
    const idx=sections.indexOf(nextPose(state.frame));
    let yaw=angles[idx];
    if(state.segment)yaw=state.segment.angle;
    else {
        for(const which of [idx,idx+1]){
            if(which<1||which>=sections.length)continue;
            const t=clamp((now-sections[which].start+11)/22,0,1);
            if(t>0&&t<1)yaw=angles[which-1]+(angles[which]-angles[which-1])*t*t*(3-2*t);
        }
    }
    if(state.yaw!==yaw||state.pitch!==0){
        state.yaw=yaw;state.pitch=0;sync();
    }
}
function chooseYoga(item,move=true){
    if(!item)return;
    turn(false);
    state.pan=[0,0];state.scale=1;state.yaw=item.angle;state.pitch=0;
    state.portrait=meta.yoga.indexOf(item)<7;state.autoPortrait=true;state.guide=move;
    $("yogaChoice").value=item.id;
    $("hint").textContent=item.id==="focus"?"목과 머리를 함께 움직인 동안 두 눈이 정면축을 향합니다. 이 컷에서는 카메라를 정면에 두세요.":item.id==="palms"?"양팔이 펴진 뒤 손바닥이 위로 향할 때 어깨·팔꿈치·손목의 두께를 살펴보세요.":"구간 반복을 누르면 선택한 자세의 준비·유지·복귀를 이어서 확인할 수 있습니다.";
    if(move){state.segment=state.segment?item:null;seek(item.id==="focus"?item.start+62:item.frame-1);}
}
function setupTest(){
    $("axis").add(new Option("관절 선택","-1"));
    for(const [i,o]of meta.axes.entries())$("axis").add(new Option(o.label+"  ["+o.range.join("°, ")+"°]",i));
    $("axis").onchange=e=>axisSlider(Number(e.target.value));
    $("degrees").oninput=e=>axisSlider(Math.max(0,Number($("axis").value)),+e.target.value);
    $("backclip").onclick=()=>{choose(state.name);$("axisBox").open=false;};
    for(const m of meta.yoga)$("yogaChoice").add(new Option(m.label,m.id));
    $("yogaChoice").onchange=e=>chooseYoga(meta.yoga.find(m=>m.id===e.target.value));
    $("showGuide").onclick=()=>{
        turn(false);state.guide=!state.guide;
        if(state.guide){state.pan=[0,0];state.scale=1;state.autoPortrait=true;}
        sync();repaint();
    };
    $("rangeLoop").onclick=()=>{
        const f=nextPose(state.frame);
        state.segment=state.segment?null:f;
        if(state.segment){seek(f.start-1);play();}
        sync();
    };
    $("orbit").onclick=()=>turn(!state.orbit);
    $("portrait").onclick=()=>{state.autoPortrait=false;state.portrait=!state.portrait;state.scale=1;state.pan=[0,0];sync();repaint()};
}

function pose(expression=null,rest=false){
    const t=state.start+state.frame/24;
    const nodes=doc.nodes.map(n=>({...n}));
    if(hand.active)applyHand(nodes);
    else if(state.axis>=0)singleAxis(nodes);
    else if(!rest)for(const ch of channels)nodes[ch.idx][ch.path]=evaluate(ch,t);
    // 영상용 표정은 등록된 얼굴 채널만 덮는다. 의상과 팔다리의 모프는 원래 프레임을 쓴다.
    if(expression){
        for(const [key,rotation] of Object.entries(expression.rotations))nodes[key].rotation=rotation;
        for(const [key,updates]of Object.entries(expression.weights)){
            const node=nodes[key],mesh=doc.meshes[node.mesh];
            const values=Array.from(node.weights||mesh.weights||new Array(mesh.primitives[0].targets.length).fill(0));
            for(const [i,v] of updates){
                if(!(i>=0&&i<values.length&&Number.isFinite(v)))throw Error("영상 표정 대상 오류");
                values[i]=v;
            }
            node.weights=values;
        }
    }
    // 가림은 표시만 바꾼다. 몸 복원과 신발만 해제하는 두 입력은 분리한다.
    if(meta.outfit && ["body","off"].includes(state.mode)){
        const sample=state.mode==="off"&&!rest&&state.axis<0?
            meta.clips[state.name].off[Math.round(state.frame)]:null;
        for(const [id,name] of Object.entries(meta.nodes)){
            const binding=meta.outfit.controls[name];
            if(!binding)continue;
            const node=nodes[Number(id)],mesh=doc.meshes[node.mesh];
            const values=Array.from(node.weights||mesh.weights||new Array(mesh.primitives[0].targets.length).fill(0));
            if(state.mode==="body"){
                for(const [j,v]of binding.body)values[j]=v;
            }else if(binding.off!=null){
                values[binding.off]=1;
                for(const [key,j] of binding.support)values[j]=sample?.weights[key]||0;
            }
            node.weights=values;
        }
    }
    matrices=new Array(nodes.length);
    function visit(i,parent){
        const m=matrix(nodes[i]);
        const world=matrices[i]=parent?multiply(parent,m):m;
        for(const child of nodes[i].children||[])visit(child,world);
    }
    for(const index of doc.scenes[doc.scene||0].nodes)visit(index,null);
    const skin=doc.skins[0],bind=read(skin.inverseBindMatrices);
    skin.joints.forEach((j,i)=>{
        const m=multiply(matrices[j],bind.subarray(16*i,16*i+16));
        for(let r=0;r<3;r++)for(let c=0;c<4;c++)vertexPose[12*i+4*r+c]=m[4*c+r];
    });
    gl.activeTexture(gl.TEXTURE1);gl.bindTexture(gl.TEXTURE_2D,rigTexture);
    gl.texSubImage2D(gl.TEXTURE_2D,0,0,0,3,skin.joints.length,gl.RGBA,gl.FLOAT,vertexPose);
    for(const piece of parts)if(piece.targets.length){
        const values=nodes[piece.id].weights||piece.weights;
        const signature=values.join(",");
        if(signature===piece.active)continue;
        for(const [field,stream]of [["POSITION",piece.xyz],["NORMAL",piece.normals]]){
            if(!stream)continue;
            stream.out ||= new Float32Array(stream.data.length);
            const data=stream.out;
            data.set(stream.data);
            values.forEach((v,i)=>{
                const id=piece.targets[i]?.[field];
                if(!v||id==null)return;
                const offset=read(id);
                for(let j=0;j<data.length;j++)data[j]+=v*offset[j];
            });
            gl.bindBuffer(gl.ARRAY_BUFFER,stream.gpu);
            gl.bufferSubData(gl.ARRAY_BUFFER,0,data);
        }
        piece.active=signature;
    }
}
function joint(key){return matrices[meta.bones[key]].slice(12,15);}
function panel(view,x,y,w,h){
    const both=state.mode==="both", isSmall=w<300;
    const spring=state.name===meta.hello;
    const height=Math.min(h*.91,w*(state.name==="Yoga"?1.075:1.27)), extent=meta.height*(state.name==="Jump"?1.218:spring?1.207:meta.hello&&state.name==="Yoga"?1.13:1.049);
    const pixels=hand.active?handPixels(w,h):state.portrait?Math.min(w,h)*state.scale/(meta.height*.367):height*state.scale/extent;
    const vertical=state.name==="Jump"?.596:spring?.574:meta.hello&&state.name==="Yoga"?.52:.497;
    const center=hand.active?handCenter():state.portrait?meta.face.slice():[0,meta.height*vertical,state.name==="SitStand"?-.095:0];
    const m=hand.active?handCamera():rotation(-state.yaw,state.pitch);
    const panX=state.pan[0],panY=state.pan[1]+(isSmall?0:7);
    const offset=[panX/pixels,-panY/pixels];
    for(let k=0;k<3;k++)center[k]-=offset[0]*m[3*k]+offset[1]*m[3*k+1];
    // 직교 단면선을 원근 화면에 겹치지 않는다. 골격과 바닥 표시는 같은 카메라를 사용한다.
    const distance=state.perspective&&!fine.on?(state.portrait?meta.lens:meta.height*1.94):0;
    const project=p=>{
        const a=p[0]-center[0],b=p[1]-center[1],c=p[2]-center[2];
        const scale=distance?pixels*distance/Math.max(.01*distance,distance-(m[2]*a+m[5]*b+m[8]*c)):pixels;
        return [x+w/2+scale*(m[0]*a+m[3]*b+m[6]*c),y+h/2-scale*(m[1]*a+m[4]*b+m[7]*c)];
    };
    const sx=canvas.width/canvas.clientWidth,sy=canvas.height/canvas.clientHeight;
    const left=Math.round(x*sx),width=Math.round((x+w)*sx)-left;
    const bottom=canvas.height-Math.round((y+h)*sy),heightGL=canvas.height-Math.round(y*sy)-bottom;
    gl.viewport(left,bottom,width,heightGL);
    gl.enable(gl.SCISSOR_TEST);gl.scissor(left,bottom,width,heightGL);
    if(!hand.active)background(x,y,w,h,project,pixels);
    const u=uniform;
    if(hand.active)gl.uniform3fv(u.handAnchor,palm().center);
    gl.uniform3fv(u.center,center);gl.uniform1f(u.distanceM,distance);
    canvas.dataset.projection=distance?"perspective":"orthographic";
    gl.uniformMatrix3fv(u.camera,false,m);
    gl.uniformMatrix3fv(u.turn,false,rotation(0,0));
    gl.uniform3fv(u.pivot,[0,0,0]);gl.uniform2f(u.zoom,2*pixels/w,2*pixels/h);
    gl.uniform1i(u.clay,state.clay?1:0);
    gl.activeTexture(gl.TEXTURE0);
    for(const p of parts){
        if(!showPiece(p,view))continue;
        gl.bindVertexArray(p.vao);gl.bindTexture(gl.TEXTURE_2D,p.tex);
        gl.uniform4fv(u.factor,p.pbr.baseColorFactor||[1,1,1,1]);
        gl.uniform1f(u.cutoff,p.mat.alphaMode==="MASK"?(p.mat.alphaCutoff??.5):.01);
        if(p.mat.doubleSided)gl.disable(gl.CULL_FACE);else gl.enable(gl.CULL_FACE);
        if(p.indices==null)gl.drawArrays(gl.TRIANGLES,0,p.count);
        else gl.drawElements(gl.TRIANGLES,p.count,p.indices,0);
    }
    if(hand.active&&gesture().prop)drawProp(m,center,2*pixels/w,2*pixels/h);
    ctx.save();ctx.beginPath();ctx.rect(x,y,w,h);ctx.clip();
    if(state.bones)(hand.active?fingerBones:drawBones)(project);
    paintSection(project,pixels);
    if(both){
        ctx.fillStyle="#314155";ctx.font="650 12px system-ui";ctx.textAlign="center";
        ctx.fillText(view==="base"?"옷만 숨김":"착장",x+w/2,y+13);
        ctx.beginPath();ctx.moveTo(x+w,y);ctx.lineTo(x+w,y+h);ctx.strokeStyle="#b5bfc84a";ctx.stroke();
    }
    ctx.restore();
}

function background(x,y,w,h,project,px){
    const c=ground;
    c.save();c.beginPath();c.rect(x,y,w,h);c.clip();
    const floor=state.mode==="off"||state.mode==="body"?(meta.outfit?.barePlane??0):(meta.outfit?.floor??0);
    const center=project([0,floor,0]),sky=Math.max(.018,Math.abs(Math.sin(state.pitch*radians)));
    for(let i of [.35,.51]){
        c.beginPath();c.ellipse(...center,px*i,px*i*sky,0,0,2*Math.PI);
        c.lineWidth=1;c.strokeStyle="#526b802e";c.stroke();
    }
    for(const s of ["l","r"]){
        const foot=joint("ball_"+s),a=project([foot[0],floor,foot[2]]);
        c.save();c.translate(...a);c.scale(1,.13+.31*sky);
        const radius=.171*px;
        const fade=c.createRadialGradient(0,0,0,0,0,radius);
        fade.addColorStop(0,"#33465854");fade.addColorStop(.5,"#35425926");fade.addColorStop(1,"#42516200");
        c.globalAlpha=clamp(1.18-(foot[1]-floor)*3.2,.19,1);
        c.fillStyle=fade;c.fillRect(-radius,-radius,2*radius,2*radius);c.restore();
    }
    if(state.name==="SitStand"){
        const anchor=meta.seat;
        c.globalAlpha=.57;c.strokeStyle="#66768a";c.lineWidth=1;
        c.beginPath();for(const [i,d]of [[-.25,-.55],[.25,-.55],[.25,-.103],[-.25,-.103]].entries()){
            const pt=project([d[0],anchor,d[1]]);
            if(!i)c.moveTo(...pt);else c.lineTo(...pt);
        }
        c.closePath();c.setLineDash([5,5]);c.stroke();c.fillStyle="#b0bbc231";c.fill();
    }
    c.restore();
}
function drawBones(project){
    const links=[["head","neck_01","spine_03","spine_02","spine_01","pelvis"]];
    for(const s of ["l","r"]){
        links.push(["pelvis","thigh_"+s,"calf_"+s,"foot_"+s,"ball_"+s]);
        links.push(["spine_03","clavicle_"+s,"upperarm_"+s,"lowerarm_"+s,"hand_"+s]);
    }
    const marked=new Set();
    for(const chain of links){
        const line=chain.map(n=>project(joint(n)));
        ctx.beginPath();line.forEach((p,i)=>i?ctx.lineTo(...p):ctx.moveTo(...p));
        ctx.strokeStyle="#fcffffd4";ctx.lineWidth=4;ctx.stroke();ctx.strokeStyle="#15575d";ctx.lineWidth=1.65;ctx.stroke();
        line.forEach((p,i)=>{
            if(marked.has(chain[i]))return;
            marked.add(chain[i]);ctx.beginPath();ctx.arc(...p,3.6,0,7);ctx.fillStyle="#04b09b";ctx.fill();
            ctx.strokeStyle="#f9ffff";ctx.lineWidth=1.5;ctx.stroke();
        });
    }
}
function draw(){
    if(!uniform)return;
    if(!fine.on&&state.name==="Yoga"&&state.axis<0&&state.autoPortrait){
        const portrait=state.frame<288;
        if(state.portrait!==portrait){state.portrait=portrait;state.pan=[0,0];state.scale=1;sync();}
    }
    guidedCamera();
    const w=canvas.clientWidth,h=canvas.clientHeight;
    if(!w||!h)return;
    const d=Math.min(window.devicePixelRatio||1,1.7);
    for(const c of [canvas,$("shadow"),$("guide")]){
        if(c.width!==Math.round(w*d)||c.height!==Math.round(h*d)){
            c.width=Math.round(w*d);c.height=Math.round(h*d);
        }
    }
    for(const c of [ctx,ground]){c.setTransform(d,0,0,d,0,0);c.clearRect(0,0,w,h);}
    gl.disable(gl.SCISSOR_TEST);
    gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
    if(fine.on)pose(meta.faceStates[fine.pose],true);else pose();
    syncSkin();
    const y=w<540?46:60, available=Math.max(140,h-y-48);
    if(state.mode==="both"){
        panel("worn",0,y,w/2,available);panel("base",w/2,y,w/2,available);
    }else panel(state.mode,0,y,w,available);
    if(basket())oppositeHand(w,y,available);
    updateLabels();
}
function repaint(){
    if(!scheduled){
        scheduled=true;
        requestAnimationFrame(()=>{scheduled=false;draw()});
    }
}
function showTime(value){return (value/24).toFixed(2)+" s";}
function updateLabels(){
    if(hand.active){handLabels();return}
    if(fine.on){fineLabel();return}
    const v=Math.round(state.frame),i=v+1;
    const cl=meta.clips[state.name],row=state.mode==="off"&&cl.off?
        [...cl.off[v].after_mm,...cl.data[v].slice(2)]:cl.data[v];
    $("slider").value=i;$("slider").style.setProperty("--pos",(100*v/state.frames)+"%");
    $("frame").textContent=String(i).padStart(2,"0")+" / "+(state.frames+1);
    $("time").textContent=showTime(v)+" / "+showTime(state.frames);
    $("clipTitle").textContent=cl.label;
    if(state.axis>=0){
        $("clipTitle").textContent=meta.axes[state.axis].label;
        $("groundStatus").textContent=state.deg+"°";
        $("frame").textContent="단독 회전";$("time").textContent="";
        for(const k of ["footL","footR","legL","legR"])$(k).textContent="—";
        $("notice").textContent="선택한 축만 회전합니다.";
        $("stamp").textContent="AXIS";
        return;
    }
    if(state.name==="Yoga"){
        const cue=nextPose(state.frame);
        $("yogaChoice").value=cue.id;
        $("yogaFrame").textContent=cue.start+"–"+cue.end+"f · "+cue.label;
        $("clipTitle").textContent=cue.label;
    }
    $("stamp").textContent="F "+String(i).padStart(2,"0");
    const flag=cl.contacts[v];
    const note=$("notice");note.className=flag?"warn":"";
    if(row){
        $("footL").textContent=Math.round(row[0])+" mm";$("footR").textContent=Math.round(row[1])+" mm";
        $("legL").textContent=Math.round(row[2])+"°";$("legR").textContent=Math.round(row[3])+"°";
        let a=row[0]<1.6,b=row[1]<1.6;
        const support=meta.outfit?.bareSole?"발바닥 기준 · ":"양말 기준 · ";
        $("groundStatus").textContent=(["base","body","both"].includes(state.mode)?"착장 기준 · ":state.mode==="off"?support:"")+(a&&b?"양발 지지":(a?"왼발 지지":b?"오른발 지지":"공중"));
        note.textContent=flag?"착장 교차 확인 · "+flag:(state.mode==="off"||state.mode==="body")?"착장 기준 · 선택 부위 교차 없음":"선택 부위 교차 없음";
        const next=cl.contacts.findIndex((k,j)=>k&&j>v);
        if(cl.contacts.some(Boolean)){
            const btn=document.createElement("button");btn.textContent="다음 교차";
            btn.onclick=()=>seek(next<0?cl.contacts.findIndex(Boolean):next);
            note.appendChild(btn);
        }
    }else{
        for(const key of ["legL","legR","footL","footR"])$(key).textContent="—";
        $("groundStatus").textContent="기존 동작";
        note.textContent="인사 클립 · 별도 관절 시험";
    }
    const root=joint("pelvis");
    $("scene").dataset.pose=JSON.stringify([state.name,i,...root]);
}
function sync(){
    if(hand.data)syncHandControls();
    if($("projectionBtn")){
        $("projectionBtn").textContent=state.perspective?"원근 · 24 FPS":"직교 · 24 FPS";
        $("projectionBtn").setAttribute("aria-pressed",state.perspective);
    }
    if(meta.outfit){
        $("outfitNote").textContent={
            worn:meta.outfit.bareSole?"발가락이 드러나는 신발과 스타킹을 함께 신습니다.":"신발을 벗겨도 양말은 남습니다.",
            base:"옷만 숨긴 상태입니다. 몸과 발은 착장 때의 모양을 유지합니다.",
            off:state.axis<0?(meta.outfit.bareSole?"발목까지 스타킹을 남기고 발바닥 높이를 맞춥니다.":"양말을 남기고 발의 접지 높이를 동작에 맞춥니다."):"신발만 벗긴 기본 발입니다. 단독 관절에는 동작 보정이 없습니다.",
            body:"옷을 걷고 몸과 발의 복원 키를 적용합니다. 높이 수치는 착장 기준입니다.",
            both:"오른쪽은 옷만 숨긴 모습입니다. 두 자세는 같은 프레임입니다."
        }[state.mode];
    }
    $("showGuide").setAttribute("aria-pressed",String(!!state.guide));
    $("rangeLoop").setAttribute("aria-pressed",String(!!state.segment));
    $("chapter").hidden=state.name!=="Yoga"||state.axis>=0;
    $("portrait").setAttribute("aria-pressed",String(state.portrait));
    $("orbit").setAttribute("aria-pressed",String(state.orbit));
    for(const id of ["play","next","prev","speed","slider"])$(id).disabled=state.axis>=0;
    for(const e of all("[data-angle]")){
        const a=Math.abs((state.yaw-Number(e.dataset.angle))%360);
        e.setAttribute("aria-pressed",String(Math.min(a,360-a)<.25));
    }
    for(const e of all("[data-mode]"))e.setAttribute("aria-pressed",String(e.dataset.mode===state.mode));
    for(const e of all("[data-clip]"))e.setAttribute("aria-pressed",String(state.axis<0&&e.dataset.clip===state.name));
    for(const key of ["clay","bones"])$(key).setAttribute("aria-pressed",String(state[key]));
    $("play").innerHTML=state.playing?btnPause:btnPlay;
    $("play").setAttribute("aria-label",state.playing?"일시 정지":"재생");
    $("play").title=state.playing?"일시 정지 (Space)":"재생 (Space)";
}
function seek(frame){
    if(state.axis>=0)return;
    if(state.segment&&(frame<state.segment.start-1||frame>=state.segment.end))state.segment=null;
    state.playing=false;state.frame=clamp(Math.round(frame),0,state.frames);
    sync();repaint();
}
function animate(t){
    if(!state.playing)return;
    if(last)delta+=clamp(t-last,0,250)*.024*Number($("speed").value);
    last=t;
    if(delta>=1){
        if(state.segment){
            const a=state.segment.start-1,b=state.segment.end-1;
            state.frame=a+((state.frame<a||state.frame>=b?0:state.frame-a)+Math.floor(delta))%(b-a);
        }else state.frame=(state.frame+Math.floor(delta))%state.frames;
        delta%=1;repaint();
    }
    if(state.playing)raf=requestAnimationFrame(animate);
}
let raf=null;
function play(){
    if(state.axis>=0)return;
    if(raf!=null)cancelAnimationFrame(raf);
    state.playing=!state.playing;delta=last=0;
    if(state.playing)raf=requestAnimationFrame(animate);
    sync();
}
function choose(name){
    if(hand.active)exitHands();
    if(fine.on)faceMode(false);
    const info=meta.clips[name];state.name=name;
    state.segment=null;state.axis=-1;$("axis").value="-1";$("degrees").value=0;$("degree").textContent="0°";$("angles").replaceChildren();
    state.portrait=false;state.scale=1;state.pan=[0,0];
    prepareClip(name);$("slider").max=state.frames+1;
    $("hint").textContent=info.info;
    $("events").replaceChildren();$("marks").replaceChildren();
    function mark(frame,css){
        const b=document.createElement("b");b.style.left=(100*frame/state.frames)+"%";b.className=css;$("marks").appendChild(b);
    }
    for(const [label,f]of info.steps){
        const button=document.createElement("button");
        button.textContent=label;button.title="프레임 "+(f+1);button.onclick=()=>seek(f);
        if(name!=="Yoga")$("events").appendChild(button);
        mark(f,"milestone");
    }
    for(const [label,f]of info.eyeEvents||[]){
        const b=document.createElement("button");
        b.className="eyeEvent";b.textContent=label;b.title="인사 표정 확대 · "+(f+1)+"프레임";
        b.onclick=()=>{
            turn(false);
            Object.assign(state,{portrait:true,autoPortrait:false,scale:1.42,yaw:0,pitch:0,pan:[0,0]});
            seek(f);sync();repaint();
        };
        $("events").appendChild(b);mark(f,"blink");
    }
    info.contacts.forEach((hit,i)=>{if(hit)mark(i,"cut")});
    if(name==="Yoga")chooseYoga(meta.yoga[0]);else seek(info.initial);
}

function controls(){
    const icons=[
      "M11 8l-2 6 5 4 2 5M9 14l-5 8m2-10 5-4 5 4 3 1",
      "M10 8v7h7v7M6 12v6h8m-8 0v5m4-14 6 3 3-1",
      "M14 8l-4 6 6 3 4 5m-10-8-5 5-4-3m5-5 4-4 7 5 4-4",
      "M12 8v6l-6 2 2 5m4-7 6 2-2 5M3 3l4 6 5-1 5 1 4-6",
      "M12 8v7l-5 3 2 4m3-7 4-3 5 3M4 6l4 5 4-3 4 2 4-4",
      "M12 8v7L4 21h16l-8-6M3 10l9-2 9 2M8 19l8 3","M12 8v7l-4 7m4-7 4 7M5 14l2-5 5-1 6 3 3-7"
    ];
    for(const [i,[name,cl]]of Object.entries(meta.clips).entries()){
        const b=document.createElement("button");b.className="clip";b.dataset.clip=name;
        const shift=[11,10,15,12,12,12,12][i]||12;
        b.innerHTML='<svg viewBox="0 0 24 26" aria-hidden="true"><circle cx="'+shift+'" cy="4" r="2.3"/><path d="'+icons[i]+'"/></svg>';
        const t=document.createElement("span");t.textContent=cl.label;
        const sub=document.createElement("small");sub.textContent=cl.detail;t.appendChild(sub);
        const sec=document.createElement("b");sec.textContent=(cl.length/24).toFixed(2)+" s";
        b.append(t,sec);b.onclick=()=>choose(name);$("clips").appendChild(b);
    }
    setupTest();
    fineControls();
    $("play").onclick=play;
    const step=n=>seek((Math.round(state.frame)+n+state.frames+1)%(state.frames+1));
    $("prev").onclick=()=>step(-1);$("next").onclick=()=>step(1);
    $("slider").oninput=e=>seek(Number(e.target.value)-1);
    for(const b of all("[data-angle]"))b.onclick=()=>{
        if(fine.on){fineAngle(Number(b.dataset.angle),true);return}
        turn(false);state.guide=false;state.yaw=Number(b.dataset.angle);state.pitch=0;sync();repaint();
    };
    for(const b of all("[data-mode]"))b.onclick=()=>{
        state.mode=b.dataset.mode;sync();repaint();
    };
    for(const key of ["clay","bones"])$(key).onclick=()=>{state[key]=!state[key];sync();repaint()};
    function zoom(k){
        state.scale=clamp(state.scale*k,.64,6.7);repaint();
    }
    $("plus").onclick=()=>zoom(1.24);$("minus").onclick=()=>zoom(1/1.24);
    $("reset").onclick=()=>{if(fine.on){faceReset();return}turn(false);state.guide=false;state.portrait=false;state.autoPortrait=false;Object.assign(state,{yaw:-31,pitch:4,pan:[0,0],scale:1});sync();repaint()};
    const stage=$("stage"), touches=new Map();
    stage.addEventListener("wheel",e=>{
        e.preventDefault();zoom(Math.exp(-e.deltaY*.001));
    },{passive:false});
    let drag=false;
    stage.onpointerdown=e=>{
        if(e.target.closest("button,.segment"))return;
        if(fine.on){stopSweep();fine.rawYaw=state.yaw;}
        turn(false);state.guide=false;stage.setPointerCapture(e.pointerId);
        touches.set(e.pointerId,[e.clientX,e.clientY]);drag=e.shiftKey||e.button===2;
    };
    stage.oncontextmenu=e=>e.preventDefault();
    stage.onlostpointercapture=stage.onpointercancel=stage.onpointerup=e=>touches.delete(e.pointerId);
    stage.onpointermove=e=>{
        const entry=touches.get(e.pointerId);if(!entry)return;
        const x=e.clientX,y=e.clientY,dx=x-entry[0],dy=y-entry[1];
        if(touches.size===2){
            const other=Array.from(touches.values()).find(z=>z!==entry);
            zoom(Math.hypot(x-other[0],y-other[1])/Math.max(1,Math.hypot(entry[0]-other[0],entry[1]-other[1])));
        }
        if(drag||e.shiftKey||touches.size===2){
            const gain=touches.size===2?.5:1;
            state.pan[0]+=dx*gain;state.pan[1]+=dy*gain;
        }else{
            if(fine.on){
                fine.rawYaw=clamp(fine.rawYaw-dx*.25,-90,90);
                state.yaw=Math.round(fine.rawYaw*2)/2;
            }else state.yaw=(state.yaw-dx*.55)%360;
            state.pitch=clamp(state.pitch+dy*.38,-78,78);
        }
        touches.set(e.pointerId,[x,y]);sync();repaint();
    };
    document.addEventListener("keydown",e=>{
        if(fine.on||e.target.closest("input,select,a")||e.altKey||e.ctrlKey||e.metaKey)return;
        const fn={Space:play,ArrowLeft:()=>step(-1),ArrowRight:()=>step(1),
            KeyF:()=>$("portrait").click(),KeyO:()=>$("orbit").click(),KeyR:()=>$("reset").click(),KeyB:()=>$("bones").click()}[e.code];
        if(fn){e.preventDefault();fn();}
    });
    document.addEventListener("visibilitychange",()=>{if(document.hidden&&state.playing)play()});
    new ResizeObserver(repaint).observe(stage);
}
async function init(){
    if(!gl)throw Error("WebGL 2가 필요합니다.");
    const packed=decode($("source").textContent.trim());
    $("source").textContent="";
    const data=new Blob([packed]).stream().pipeThrough(new DecompressionStream("gzip"));
    source=new Uint8Array(await new Response(data).arrayBuffer());
    const bytes=new DataView(source.buffer),sz=bytes.getUint32(12,true);
    if(bytes.getUint32(0,true)!==0x46546c67||bytes.byteLength!==meta.size)throw Error("GLB 크기가 다릅니다.");
    doc=JSON.parse(new TextDecoder().decode(source.subarray(20,20+sz)));
    binaryStart=28+sz;
    if(doc.skins.length!==1)throw Error("하나의 연결 리그가 필요합니다.");
    uniform=program();
    gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LEQUAL);
    gl.vertexAttrib4f(2,1,1,1,1);
    gl.vertexAttrib4f(3,0,0,0,0);
    gl.vertexAttrib4f(4,1,0,0,0);
    const white=texture();
    gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,1,1,0,gl.RGBA,gl.UNSIGNED_BYTE,new Uint8Array([255,255,255,255]));
    rigTexture=texture();
    vertexPose=new Float32Array(12*doc.skins[0].joints.length);
    gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA32F,3,vertexPose.length/12,0,gl.RGBA,gl.FLOAT,vertexPose);
    for(const [id,name]of Object.entries(meta.nodes)){
        const node=doc.nodes[id],mesh=doc.meshes[node.mesh];
        if(node.skin!==0)throw Error("스킨 누락 · "+name);
        for(const p of mesh.primitives){
            const mat=doc.materials?.[p.material]||{},pbr=mat.pbrMetallicRoughness||{};
            const tex=await diffuse(pbr.baseColorTexture)||white;
            const v=p.attributes,vao=gl.createVertexArray();gl.bindVertexArray(vao);
            const xyz=attribute(0,v.POSITION),normals=attribute(1,v.NORMAL);
            attribute(2,v.COLOR_0);attribute(3,v.JOINTS_0);attribute(4,v.WEIGHTS_0);
            attribute(5,v["TEXCOORD_"+(pbr.baseColorTexture?.texCoord||0)]);
            if(p.indices!=null)buffer(read(p.indices),gl.ELEMENT_ARRAY_BUFFER);
            const targets=p.targets||[];
            parts.push({id,name,mat,pbr,xyz,normals,tex,vao,
                base:meta.base.includes(name),worn:meta.worn.includes(name),
                body:meta.base.includes(name),off:meta.worn.includes(name)&&!meta.outfit?.hidden.includes(name),
                count:doc.accessors[p.indices??v.POSITION].count,indices:doc.accessors[p.indices]?.componentType,
                targets,weights:node.weights||mesh.weights||new Array(targets.length).fill(0)});
            gl.bindVertexArray(null);
        }
    }
    if(location.pathname.includes("/projects/") && meta.gazePath){
        document.querySelector("nav .right>a").href=meta.gazePath;
    }
    $("outfit").hidden=!meta.outfit;
    if($("projectionBtn")){
        if(meta.outfit)$("scope").textContent="착장에서는 밑창, 신발 해제에서는 "+(meta.outfit.bareSole?"발바닥":"양말")+"의 실제 높이를 표시합니다. 옷 숨김과 소체 복원에서는 착장 조건을 함께 참조합니다. 등록된 부품 사이의 삼각형 교차는 동작별로 확인하세요.";
        $("projectionBtn").onclick=()=>{state.perspective=!state.perspective;sync();repaint()};
    }
    $("edition").textContent=meta.asset.slice(0,10);
    $("edition").title="GLB · "+meta.asset;
    doc.nodes.forEach((node,i)=>indices.set(node.name,i));
    await setupHands();
    // ResizeObserver의 첫 그리기도 손 데이터와 초기 클립이 준비된 뒤에 실행한다.
    controls();
    function direct(){
        const [target, number, angle, mode, overlay, region]=location.hash.slice(1).split("/");
        choose(Object.hasOwn(meta.clips,target)?target:(meta.hello||"Walk"));
        if((target==="hands"||target==="grip")&&hand.data){
            enterHand(target==="grip"&&Object.keys(hand.data.objects||{}).length>0);
            return;
        }
        if(target==="face"&&meta.faceStates){
            faceMode(true,number&&Number.isFinite(+number)?+number:39,angle,mode);
            if(scan&&overlay==="lines"){
                posing.area=Object.hasOwn(scan.areas,region)?region:"cheek";
                posing.visible=true;sync();repaint();
            }
            return;
        }
        if(number && Number.isInteger(+number) && +number>0 && +number<=state.frames+1)state.frame=+number-1;
        if(angle && Number.isFinite(+angle)){state.yaw=clamp(+angle,-180,180);state.pitch=0;}
        if(["base","worn","both"].includes(mode)||(meta.outfit&&["off","body"].includes(mode)))state.mode=mode;
        state.bones=overlay==="bones"||overlay==="clay";
        state.clay=overlay==="clay";
        if(state.name==="Yoga"&&number){
            chooseYoga(nextPose(state.frame),false);
            if(angle&&Number.isFinite(+angle))state.yaw=clamp(+angle,-180,180);
        }
        const portrait=overlay==="portrait"&&!!meta.clips[state.name].eyeEvents;
        if(portrait){state.portrait=true;state.autoPortrait=false;}
        state.scale=portrait?1.42:1;state.pan=[0,0];sync();repaint();
    }
    window.addEventListener("hashchange",direct);
    direct();draw();
    if(gl.getError()!==gl.NO_ERROR)throw Error("3D 화면을 초기화하지 못했습니다.");
    $("loading").hidden=true;
    document.documentElement.dataset.ready="yes";
    window.ready=true;
}
init().catch(e=>{
    $("loading").textContent="동작 화면을 열지 못했습니다. "+e.message;
    console.error(e);
});
